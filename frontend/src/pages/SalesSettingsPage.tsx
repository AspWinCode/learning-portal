import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  Autocomplete,
  Box,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  FormControlLabel,
  IconButton,
  InputLabel,
  MenuItem,
  Paper,
  Select,
  Stack,
  Switch,
  Tab,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Tabs,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material';
import { Add as AddIcon, ContentCopy as ContentCopyIcon, Delete as DeleteIcon, DragIndicator as DragIndicatorIcon, Edit as EditIcon, Lock as LockIcon } from '@mui/icons-material';
import { DndContext, PointerSensor, closestCenter, useSensor, useSensors, type DragEndEvent } from '@dnd-kit/core';
import { SortableContext, arrayMove, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { useNavigate, useSearchParams } from 'react-router-dom';
import Layout from '../components/Layout';
import OwnerWorkspaceSettingsSection from '../components/ownerWorkspace/OwnerWorkspaceSettingsSection';
import { GoogleContactsSyncPanel } from '../components/ownerWorkspace/GoogleContactsSyncPanel';
import PwaSettingsSection from '../components/PwaSettingsSection';
import StudentQuestionnairesSettingsSection from '../components/StudentQuestionnairesSettingsSection';
import TrainerRatesSettingsSection from '../components/TrainerRatesSettingsSection';
import { useAuth } from '../contexts/AuthContext';
import { PersonRegistryContent } from './PersonRegistryPage';
import { ProgramMakeupContent } from './SalesProgramMakeupPage';
import { abonementsApi, campaignsApi, financeApi, maxApi, ownerWorkspaceApi, salesApi, settingsApi, studentPortalAdminApi } from '../services/api';
import { extractApiError } from '../utils/extractApiError';
import { hasPermission } from '../utils/permissions';
import { applyPhoneMask, isValidPhone } from '../utils/phoneMask';
import { transliterate } from '../utils/transliterate';
import {
  Abonement,
  ABONEMENT_FORMAT_LABELS,
  AbonementFormat,
  AccountTemplate,
  LeadInfoTemplate,
  LeadSource,
  LeadStatus,
  LeadStatusOption,
  LeadTaskStatusOption,
  LeadTaskTemplate,
  SalesCity,
  SalesSchool,
  SalesSchoolContact,
  SalesClass,
  CampaignDictionaryItem,
  CampaignSettings,
  FinanceModelTemplate,
  FinanceTemplateArticleNode,
  FinanceTemplateMetric,
  LearningLink,
  PaymentLink,
  LeadPipelineStage,
  OwnerWorkspaceContact,
} from '../types';

const ALL_LEAD_STATUSES: LeadStatus[] = [
  'new', 'messaged', 'contacted', 'no_answer', 'demo', 'invoice_sent', 'won', 'lost',
  'thinking', 'refused', 'trial_scheduled', 'event_registered', 'decided_immediately', 'later',
];

const leadStatusLabels: Record<LeadStatus, string> = {
  new: 'Новый',
  messaged: 'Написали в мессенджер',
  contacted: 'Дозвонились / Связались',
  no_answer: 'Недозвон',
  demo: 'Состоялось',
  invoice_sent: 'Оформление',
  won: 'Ученик',
  lost: 'Отказ (архив)',
  thinking: 'Думают',
  refused: 'Отказ',
  trial_scheduled: 'Запланировали',
  event_registered: 'Записали на мероприятие',
  decided_immediately: 'Решил заниматься сразу',
  later: 'Возможно позже',
};

const isEmailValid = (email: string) =>
  !email.trim() || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());

type NewSchoolData = {
  name: string; city: string; district: string;
  director: string; email: string; address: string; phone: string; website: string;
};

const NewSchoolForm: React.FC<{ onAdd: (data: NewSchoolData) => Promise<void> }> = ({ onAdd }) => {
  const [form, setForm] = React.useState<NewSchoolData>(
    { name: '', city: '', district: '', director: '', email: '', address: '', phone: '', website: '' }
  );
  const set = (field: keyof NewSchoolData) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm(prev => ({ ...prev, [field]: e.target.value }));

  const handleAdd = async () => {
    if (!form.name.trim()) return;
    if (!isEmailValid(form.email)) return;
    await onAdd(form);
    setForm({ name: '', city: '', district: '', director: '', email: '', address: '', phone: '', website: '' });
  };

  return (
    <Box sx={{ display: 'flex', gap: 1, mb: 1 }}>
      <TextField size="small" label="Новая школа" value={form.name} onChange={set('name')} />
      <TextField size="small" label="Город" value={form.city} onChange={set('city')} />
      <TextField size="small" label="Район" value={form.district} onChange={set('district')} />
      <TextField size="small" label="Директор/ИО" value={form.director} onChange={set('director')} />
      <TextField size="small" label="Почта" type="email" value={form.email} error={!isEmailValid(form.email)} onChange={set('email')} />
      <TextField size="small" label="Адрес" value={form.address} onChange={set('address')} />
      <TextField size="small" label="Телефон" value={form.phone} onChange={set('phone')} />
      <TextField size="small" label="Сайт" value={form.website} onChange={set('website')} />
      <Button variant="contained" onClick={handleAdd} disabled={!form.name.trim() || !isEmailValid(form.email)}>
        Добавить
      </Button>
    </Box>
  );
};

const SchoolSearchField: React.FC<{ onSearch: (q: string) => void }> = ({ onSearch }) => {
  const [value, setValue] = React.useState('');
  const timerRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const q = e.target.value;
    setValue(q);
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => onSearch(q), 350);
  };

  return (
    <TextField
      size="small"
      placeholder="Поиск по названию, городу, директору..."
      value={value}
      onChange={handleChange}
      sx={{ flex: 1, maxWidth: 400 }}
    />
  );
};

const SortableStageRow: React.FC<{ id: string; children: React.ReactNode }> = ({ id, children }) => {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id });
  return (
    <Box
      ref={setNodeRef}
      sx={{
        transform: CSS.Transform.toString(transform),
        transition,
        opacity: isDragging ? 0.5 : 1,
        display: 'flex',
        alignItems: 'flex-start',
        gap: 1,
        p: 1.5,
        mb: 1,
        border: '1px solid',
        borderColor: 'divider',
        borderRadius: 1,
        bgcolor: 'background.paper',
      }}
    >
      <Box {...attributes} {...listeners} sx={{ cursor: 'grab', pt: 1, color: 'text.secondary' }}>
        <DragIndicatorIcon fontSize="small" />
      </Box>
      <Box sx={{ flex: 1 }}>{children}</Box>
    </Box>
  );
};

const SalesSettingsPage: React.FC = () => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [error, setError] = useState('');
  const [portalSettings, setPortalSettings] = useState<{ show_abonement: boolean; useful_links: { id: number; title: string; url: string; description?: string | null }[] }>({ show_abonement: false, useful_links: [] });
  const [portalSettingsLoading, setPortalSettingsLoading] = useState(false);
  const [sources, setSources] = useState<LeadSource[]>([]);
  const [templates, setTemplates] = useState<LeadTaskTemplate[]>([]);
  const [statuses, setStatuses] = useState<LeadTaskStatusOption[]>([]);
  const [leadStatuses, setLeadStatuses] = useState<LeadStatusOption[]>([]);
  const [infoTemplates, setInfoTemplates] = useState<LeadInfoTemplate[]>([]);
  const [newSource, setNewSource] = useState('');
  const [newTemplate, setNewTemplate] = useState('');
  const [newStatus, setNewStatus] = useState('');
  const [newStatusClosed, setNewStatusClosed] = useState(false);
  const [newLeadStatus, setNewLeadStatus] = useState('');
  const [newLeadStatusBase, setNewLeadStatusBase] = useState<LeadStatus>('new');
  const [newInfoTemplateName, setNewInfoTemplateName] = useState('');
  const [newInfoTemplateBody, setNewInfoTemplateBody] = useState('');
  const [cities, setCities] = useState<SalesCity[]>([]);
  const [newCity, setNewCity] = useState('');
  const [schools, setSchools] = useState<SalesSchool[]>([]);
  const [schoolSearch, setSchoolSearch] = useState('');
  const [schoolCity, setSchoolCity] = useState('');
  const [schoolPage, setSchoolPage] = useState(0);
  const [schoolTotal, setSchoolTotal] = useState(0);
  const SCHOOL_PAGE_SIZE = 100;
  const [searchParams] = useSearchParams();
  const [settingsTab, setSettingsTab] = useState(searchParams.get('tab') || 'schools');
  const canAccessPersons = hasPermission(user, 'persons.access');
  const canAccessTrainerRates = hasPermission(user, 'owner_calculations.access');
  const [schoolImportFile, setSchoolImportFile] = useState<File | null>(null);
  const [editingSchool, setEditingSchool] = useState<SalesSchool | null>(null);
  const [editSchoolDraft, setEditSchoolDraft] = useState<{
    name: string; city: string; district: string; director: string; email: string; address: string; phone: string; website: string; is_active: boolean;
  } | null>(null);
  const [editSchoolSaving, setEditSchoolSaving] = useState(false);
  const [editSchoolError, setEditSchoolError] = useState('');
  const [schoolContacts, setSchoolContacts] = useState<SalesSchoolContact[]>([]);
  const [schoolContactsLoading, setSchoolContactsLoading] = useState(false);
  const [contactForm, setContactForm] = useState<{ full_name: string; position: string; phone: string; phone_extra: string; email: string; note: string } | null>(null);
  const [editingContact, setEditingContact] = useState<SalesSchoolContact | null>(null);
  const [contactSaving, setContactSaving] = useState(false);
  const [contactError, setContactError] = useState('');
  const [contactInputValue, setContactInputValue] = useState('');
  const [contactSuggestions, setContactSuggestions] = useState<OwnerWorkspaceContact[]>([]);
  const [contactSuggestionsLoading, setContactSuggestionsLoading] = useState(false);
  const [schoolImportResult, setSchoolImportResult] = useState<{
    created: number;
    updated: number;
    skipped: number;
    errors: string[];
  } | null>(null);
  const [classes, setClasses] = useState<SalesClass[]>([]);
  const [newClass, setNewClass] = useState('');
  const [tochkaDateFrom, setTochkaDateFrom] = useState('');
  const [tochkaDateTo, setTochkaDateTo] = useState('');
  const [tochkaImportLoading, setTochkaImportLoading] = useState(false);
  const [tochkaImportResult, setTochkaImportResult] = useState<{
    applied: Array<{ payer_name: string; amount: number; date: string; student_name?: string }>;
    no_match: Array<{ payer_name: string; amount: number; date: string }>;
    ambiguous: Array<{ payer_name: string; amount: number; date: string; candidates?: Array<{ student_name?: string; parent_full_name?: string }> }>;
  } | null>(null);
  const [abonements, setAbonements] = useState<Abonement[]>([]);
  const [newAbonement, setNewAbonement] = useState<{
    name: string;
    price: number | '';
    abonement_format: '' | AbonementFormat;
  }>({ name: '', price: '', abonement_format: '' });
  const [accountTemplates, setAccountTemplates] = useState<AccountTemplate[]>([]);
  const [newAccountTemplate, setNewAccountTemplate] = useState<{ name: string; format: '' | 'group' | 'individual' }>({
    name: '',
    format: '',
  });
  const [importAccounts, setImportAccounts] = useState<Array<{ id: number; code: string; name: string; owner_scope: string }>>([]);
  const [newImportAccount, setNewImportAccount] = useState({ name: '', code: '' });
  const [financeTargets, setFinanceTargets] = useState<Array<{ id: number; code: string; name: string }>>([]);
  const [newFinanceTarget, setNewFinanceTarget] = useState({ name: '', code: '' });
  const [financeTemplates, setFinanceTemplates] = useState<FinanceModelTemplate[]>([]);
  const [templateDialogOpen, setTemplateDialogOpen] = useState(false);
  const [editingTemplate, setEditingTemplate] = useState<FinanceModelTemplate | null>(null);
  const [templateName, setTemplateName] = useState('');
  const [templateKey, setTemplateKey] = useState('');
  const [templateArticles, setTemplateArticles] = useState<FinanceTemplateArticleNode[]>([]);
  const [templateMetrics, setTemplateMetrics] = useState<FinanceTemplateMetric[]>([]);
  const [articleDialogOpen, setArticleDialogOpen] = useState(false);
  const [editingArticlePath, setEditingArticlePath] = useState<number[] | null>(null);
  const [articleName, setArticleName] = useState('');
  const [articleCode, setArticleCode] = useState('');
  const [articleDirection, setArticleDirection] = useState<'income' | 'expense'>('expense');
  const [articleParentPath, setArticleParentPath] = useState<number[] | null>(null);
  const articleCodeUserEdited = useRef(false);
  const [metricDialogOpen, setMetricDialogOpen] = useState(false);
  const [editingMetricIndex, setEditingMetricIndex] = useState<number | null>(null);
  const [metricName, setMetricName] = useState('');
  const [metricFormula, setMetricFormula] = useState('');
  const [metricUnit, setMetricUnit] = useState('');
  const [b2bDistricts, setB2bDistricts] = useState<string[]>([]);
  const [newDistrict, setNewDistrict] = useState('');
  const [campaignSettings, setCampaignSettings] = useState<CampaignSettings | null>(null);
  const [newCampaignSetting, setNewCampaignSetting] = useState({
    types: '',
    formats: '',
    scales: '',
  });
  const [refusedReasons, setRefusedReasons] = useState<string[]>([]);
  const [newRefusedReason, setNewRefusedReason] = useState('');
  const [pipelineStageDraft, setPipelineStageDraft] = useState<LeadPipelineStage[]>([]);
  const [pipelineStagesSaving, setPipelineStagesSaving] = useState(false);
  const [pipelineStagesError, setPipelineStagesError] = useState('');
  const [learningLinks, setLearningLinks] = useState<LearningLink[]>([]);
  const [newLearningLinkName, setNewLearningLinkName] = useState('');
  const [newLearningLinkUrl, setNewLearningLinkUrl] = useState('');
  const [editingLearningLinkId, setEditingLearningLinkId] = useState<string | null>(null);
  const [editingLearningLinkName, setEditingLearningLinkName] = useState('');
  const [editingLearningLinkUrl, setEditingLearningLinkUrl] = useState('');
  const [copiedLearningLinkId, setCopiedLearningLinkId] = useState<string | null>(null);
  const [paymentLinks, setPaymentLinks] = useState<PaymentLink[]>([]);
  const [newPaymentLinkName, setNewPaymentLinkName] = useState('');
  const [newPaymentLinkUrl, setNewPaymentLinkUrl] = useState('');
  const [editingPaymentLinkId, setEditingPaymentLinkId] = useState<string | null>(null);
  const [editingPaymentLinkName, setEditingPaymentLinkName] = useState('');
  const [editingPaymentLinkUrl, setEditingPaymentLinkUrl] = useState('');
  const [copiedPaymentLinkId, setCopiedPaymentLinkId] = useState<string | null>(null);
  const [maxPersonalConfigured, setMaxPersonalConfigured] = useState(false);
  const [maxPersonalProvider, setMaxPersonalProvider] = useState<'greenapi' | 'api_messenger' | null>(null);
  const [maxQrImg, setMaxQrImg] = useState<string | null>(null);
  const [maxQrLoading, setMaxQrLoading] = useState(false);
  const [notesEnabledRoles, setNotesEnabledRoles] = useState<string[]>(['owner']);
  const [notesSaving, setNotesSaving] = useState(false);

  const loadData = async () => {
    const errors: string[] = [];
    const load = async <T,>(name: string, fn: () => Promise<T>, setter: (v: T) => void) => {
      try {
        const data = await fn();
        setter(data);
      } catch (err: any) {
        const msg = extractApiError(err, 'Ошибка загрузки');
        errors.push(`${name}: ${msg}`);
      }
    };
    await Promise.all([
      load('Шаблоны инфо', () => salesApi.listLeadInfoTemplates(false), setInfoTemplates),
      load('Источники лида', () => salesApi.listLeadSources(false), setSources),
      load('Шаблоны задач', () => salesApi.listLeadTaskTemplates(false), setTemplates),
      load('Статусы задач', () => salesApi.listLeadTaskStatuses(false), setStatuses),
      load('Статусы лида', () => salesApi.listLeadStatuses(false), setLeadStatuses),
      load('Города', () => salesApi.listSalesCities(false), setCities),
      load('Классы', () => salesApi.listSalesClasses(false), setClasses),
      load('Абонементы', () => abonementsApi.getAll({ status_filter: 'active' }), setAbonements),
      load('Шаблоны счетов', () => salesApi.listAccountTemplates(), setAccountTemplates),
      load('Счета для импорта', () => financeApi.listAccounts(), setImportAccounts),
      load('Проекты (финансы)', () => financeApi.listTargets(), setFinanceTargets),
      load('Шаблоны финансовых моделей', () => financeApi.listModelTemplates(), setFinanceTemplates),
      load('Районы B2B', async () => (await settingsApi.getB2BDistricts()).items, setB2bDistricts),
      load('Работа со школами', () => campaignsApi.getSettings(), setCampaignSettings),
      load('Причины отказа', async () => (await settingsApi.getRefusedReasons()).items, setRefusedReasons),
      load(
        'Этапы воронки лидов',
        async () => (await settingsApi.getLeadPipelineStages()).items,
        (items) => setPipelineStageDraft([...items].sort((a, b) => a.position - b.position))
      ),
      load('Ссылки на обучение', async () => (await settingsApi.getLearningLinks()).items, setLearningLinks),
      load('Ссылки для оплаты', async () => (await settingsApi.getPaymentLinks()).items, setPaymentLinks),
      load('Доступ к заметкам', async () => (await settingsApi.getNotesEnabledRoles()).enabled_roles, setNotesEnabledRoles),
    ]);
    maxApi.isConfigured().then((r) => {
      setMaxPersonalConfigured(!!r.personal);
      setMaxPersonalProvider(r.personal_provider ?? null);
    }).catch(() => setMaxPersonalConfigured(false));
    if (errors.length) {
      const hint = errors.some((e) => e.includes('Not Found') || e.includes('404'))
        ? ' Убедитесь, что на сервере выполнен deploy и миграции (alembic upgrade head).'
        : '';
      setError(errors.join(' ') + hint);
    } else {
      setError('');
    }
  };

  const loadSchools = async (search = schoolSearch, page = schoolPage, city = schoolCity) => {
    try {
      const data = await salesApi.listSalesSchools(false, search || undefined, SCHOOL_PAGE_SIZE, page * SCHOOL_PAGE_SIZE, city || undefined);
      setSchools(data);
      setSchoolTotal(data.length < SCHOOL_PAGE_SIZE && page === 0 ? data.length : (page + 1) * SCHOOL_PAGE_SIZE + (data.length === SCHOOL_PAGE_SIZE ? 1 : 0));
    } catch (err: any) {
      setError(extractApiError(err, 'Ошибка загрузки школ'));
    }
  };

  useEffect(() => {
    loadData();
    loadSchools('', 0, '');
    studentPortalAdminApi.getPortalSettings().then(setPortalSettings).catch(() => {});
  }, []);

  useEffect(() => {
    const nextTab = searchParams.get('tab') || 'schools';
    if (nextTab === 'persons' && !canAccessPersons) {
      setSettingsTab('schools');
    } else if (nextTab === 'trainerRates' && !canAccessTrainerRates) {
      setSettingsTab('schools');
    } else {
      setSettingsTab(nextTab);
    }
  }, [canAccessPersons, canAccessTrainerRates, searchParams]);

  const safeAction = async (fn: () => Promise<any>) => {
    try {
      await fn();
      setError('');
      await Promise.all([loadData(), loadSchools()]);
    } catch (err: any) {
      setError(extractApiError(err, 'Ошибка сохранения'));
    }
  };

  const pipelineAssignedStatusColumn = useMemo(() => {
    const map: Partial<Record<LeadStatus, number>> = {};
    pipelineStageDraft.forEach((col, idx) => {
      [col.primary_status, ...col.grouped_statuses].forEach((st) => {
        if (st) map[st] = idx;
      });
    });
    return map;
  }, [pipelineStageDraft]);

  const pipelineUnassignedStatuses = useMemo(
    () => ALL_LEAD_STATUSES.filter((st) => pipelineAssignedStatusColumn[st] === undefined),
    [pipelineAssignedStatusColumn]
  );

  const pipelineStagesInvalid =
    pipelineStageDraft.length === 0 ||
    pipelineUnassignedStatuses.length > 0 ||
    pipelineStageDraft.some((c) => !c.label.trim() || !c.primary_status);

  const handlePipelineColumnStatusesChange = (idx: number, newSelected: LeadStatus[]) => {
    setPipelineStageDraft((prev) => {
      // Сначала забираем выбранные статусы у ЛЮБЫХ других колонок, где они сейчас закреплены,
      // чтобы статус мог быть только в одном месте — иначе список для новой/пустой колонки
      // всегда пуст, так как все 12 статусов уже разобраны по существующим колонкам.
      const stripped = prev.map((col, i) => {
        if (i === idx) return col;
        const loseePrimary = newSelected.includes(col.primary_status);
        const remainingGrouped = col.grouped_statuses.filter((s) => !newSelected.includes(s));
        if (!loseePrimary) {
          return { ...col, grouped_statuses: remainingGrouped };
        }
        if (remainingGrouped.length > 0) {
          return { ...col, primary_status: remainingGrouped[0], grouped_statuses: remainingGrouped.slice(1) };
        }
        return { ...col, primary_status: '' as LeadStatus, grouped_statuses: [] };
      });
      return stripped.map((col, i) => {
        if (i !== idx) return col;
        if (newSelected.length === 0) {
          return { ...col, primary_status: '' as LeadStatus, grouped_statuses: [] };
        }
        const primary = newSelected.includes(col.primary_status) ? col.primary_status : newSelected[0];
        const grouped = newSelected.filter((s) => s !== primary);
        return { ...col, primary_status: primary, grouped_statuses: grouped };
      });
    });
  };

  const handlePipelinePrimaryStatusChange = (idx: number, newPrimary: LeadStatus) => {
    setPipelineStageDraft((prev) =>
      prev.map((col, i) => {
        if (i !== idx) return col;
        const all = [col.primary_status, ...col.grouped_statuses].filter(Boolean) as LeadStatus[];
        if (!all.includes(newPrimary)) return col;
        return { ...col, primary_status: newPrimary, grouped_statuses: all.filter((s) => s !== newPrimary) };
      })
    );
  };

  const handlePipelineLabelChange = (idx: number, value: string) => {
    setPipelineStageDraft((prev) => prev.map((c, i) => (i === idx ? { ...c, label: value } : c)));
  };

  const handlePipelineColorChange = (idx: number, value: string) => {
    setPipelineStageDraft((prev) => prev.map((c, i) => (i === idx ? { ...c, color: value || null } : c)));
  };

  const handlePipelineAddColumn = () => {
    setPipelineStageDraft((prev) => [
      ...prev,
      {
        key: `custom_${Date.now()}`,
        label: 'Новая колонка',
        color: null,
        primary_status: '' as LeadStatus,
        grouped_statuses: [],
        position: prev.length,
      },
    ]);
  };

  const handlePipelineRemoveColumn = (idx: number) => {
    setPipelineStageDraft((prev) => prev.filter((_, i) => i !== idx).map((c, i) => ({ ...c, position: i })));
  };

  const pipelineDndSensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }));

  const handlePipelineStagesDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    setPipelineStageDraft((prev) => {
      const oldIndex = prev.findIndex((c) => c.key === active.id);
      const newIndex = prev.findIndex((c) => c.key === over.id);
      if (oldIndex < 0 || newIndex < 0) return prev;
      return arrayMove(prev, oldIndex, newIndex).map((c, i) => ({ ...c, position: i }));
    });
  };

  const handleSavePipelineStages = async () => {
    setPipelineStagesSaving(true);
    setPipelineStagesError('');
    try {
      const res = await settingsApi.setLeadPipelineStages(pipelineStageDraft);
      setPipelineStageDraft([...res.items].sort((a, b) => a.position - b.position));
    } catch (err: any) {
      setPipelineStagesError(extractApiError(err, 'Не удалось сохранить этапы воронки'));
    } finally {
      setPipelineStagesSaving(false);
    }
  };

  const countArticles = (nodes: FinanceTemplateArticleNode[]): number =>
    nodes.reduce((sum, n) => sum + 1 + countArticles(n.children || []), 0);

  const getNodeByPath = (nodes: FinanceTemplateArticleNode[], path: number[]): FinanceTemplateArticleNode | null => {
    if (path.length === 0) return null;
    const node = nodes[path[0]];
    if (!node) return null;
    if (path.length === 1) return node;
    return getNodeByPath(node.children || [], path.slice(1));
  };

  const flattenArticleNodes = (
    nodes: FinanceTemplateArticleNode[],
    path: number[] = [],
    level = 0
  ): Array<FinanceTemplateArticleNode & { path: number[]; level: number }> =>
    nodes.flatMap((node, i) => [
      { ...node, path: [...path, i], level },
      ...flattenArticleNodes(node.children || [], [...path, i], level + 1),
    ]);

  const updateNodeAtPath = (
    nodes: FinanceTemplateArticleNode[],
    path: number[],
    updater: (n: FinanceTemplateArticleNode) => FinanceTemplateArticleNode
  ): FinanceTemplateArticleNode[] => {
    if (path.length === 0) return nodes;
    return nodes.map((n, i) => {
      if (i !== path[0]) return n;
      if (path.length === 1) return updater(n);
      return { ...n, children: updateNodeAtPath(n.children || [], path.slice(1), updater) };
    });
  };

  const deleteNodeAtPath = (nodes: FinanceTemplateArticleNode[], path: number[]): FinanceTemplateArticleNode[] => {
    if (path.length === 1) return nodes.filter((_, i) => i !== path[0]);
    return nodes.map((n, i) => {
      if (i !== path[0]) return n;
      return { ...n, children: deleteNodeAtPath(n.children || [], path.slice(1)) };
    });
  };

  const addNodeAtPath = (
    nodes: FinanceTemplateArticleNode[],
    parentPath: number[] | null,
    node: FinanceTemplateArticleNode
  ): FinanceTemplateArticleNode[] => {
    if (!parentPath || parentPath.length === 0) return [...nodes, node];
    return nodes.map((n, i) => {
      if (i !== parentPath[0]) return n;
      if (parentPath.length === 1) return { ...n, children: [...(n.children || []), node] };
      return { ...n, children: addNodeAtPath(n.children || [], parentPath.slice(1), node) };
    });
  };

  const openAddArticle = (parentPath: number[] | null) => {
    setEditingArticlePath(null);
    setArticleParentPath(parentPath);
    setArticleName('');
    setArticleCode('');
    articleCodeUserEdited.current = false;
    const parentNode = parentPath ? getNodeByPath(templateArticles, parentPath) : null;
    setArticleDirection((parentNode?.direction === 'income' ? 'income' : 'expense') as 'income' | 'expense');
    setArticleDialogOpen(true);
  };

  const openEditArticle = (path: number[]) => {
    const node = getNodeByPath(templateArticles, path);
    if (!node) return;
    setEditingArticlePath(path);
    setArticleParentPath(null);
    setArticleName(node.name);
    setArticleCode(node.code || '');
    articleCodeUserEdited.current = true;
    setArticleDirection(node.direction === 'income' ? 'income' : 'expense');
    setArticleDialogOpen(true);
  };

  const saveArticleNode = () => {
    const node: FinanceTemplateArticleNode = {
      code: articleCode.trim() || articleName.trim().toLowerCase().replace(/\s+/g, '_'),
      name: articleName.trim(),
      direction: articleDirection,
    };
    if (editingArticlePath) {
      setTemplateArticles((prev) => updateNodeAtPath(prev, editingArticlePath, (old) => ({ ...old, ...node })));
    } else {
      setTemplateArticles((prev) => addNodeAtPath(prev, articleParentPath, { ...node, children: [] }));
    }
    setArticleDialogOpen(false);
  };

  const openAddMetric = () => {
    setEditingMetricIndex(null);
    setMetricName('');
    setMetricFormula('');
    setMetricUnit('');
    setMetricDialogOpen(true);
  };

  const openEditMetric = (index: number) => {
    const m = templateMetrics[index];
    setEditingMetricIndex(index);
    setMetricName(m.name);
    setMetricFormula(m.formula);
    setMetricUnit(m.unit || '');
    setMetricDialogOpen(true);
  };

  const saveMetricItem = () => {
    const metric: FinanceTemplateMetric = { name: metricName.trim(), formula: metricFormula.trim(), unit: metricUnit.trim() || undefined };
    if (editingMetricIndex !== null) {
      setTemplateMetrics((prev) => prev.map((m, i) => (i === editingMetricIndex ? metric : m)));
    } else {
      setTemplateMetrics((prev) => [...prev, metric]);
    }
    setMetricDialogOpen(false);
  };

  const saveTemplate = async () => {
    if (!templateName.trim()) return;
    try {
      let saved: FinanceModelTemplate;
      if (editingTemplate) {
        saved = await financeApi.updateModelTemplate(editingTemplate.id, {
          name: templateName.trim(),
          articles: templateArticles,
          metrics: templateMetrics,
        });
        setFinanceTemplates((prev) => prev.map((t) => (t.id === saved.id ? saved : t)));
      } else {
        const key = templateKey.trim() || templateName.trim().toLowerCase().replace(/\s+/g, '_');
        saved = await financeApi.createModelTemplate({
          key,
          name: templateName.trim(),
          articles: templateArticles,
          metrics: templateMetrics,
        });
        setFinanceTemplates((prev) => [...prev, saved]);
      }
      setTemplateDialogOpen(false);
      setError('');
    } catch (err: any) {
      setError(extractApiError(err, 'Не удалось сохранить шаблон'));
    }
  };

  const openEditSchool = async (school: SalesSchool) => {
    setEditingSchool(school);
    setSchoolContacts(school.contacts ?? []);
    setContactForm(null);
    setEditingContact(null);
    setContactError('');
    setEditSchoolDraft({
      name: school.name,
      city: school.city || '',
      district: school.district || '',
      director: school.director || '',
      email: school.email || '',
      address: school.address || '',
      phone: school.phone || '',
      website: school.website || '',
      is_active: school.is_active,
    });
    setEditSchoolError('');
  };

  const saveEditSchool = async () => {
    if (!editingSchool || !editSchoolDraft) return;
    if (!editSchoolDraft.name.trim()) { setEditSchoolError('Название обязательно'); return; }
    if (editSchoolDraft.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(editSchoolDraft.email.trim())) {
      setEditSchoolError('Некорректная почта'); return;
    }
    setEditSchoolSaving(true);
    setEditSchoolError('');
    try {
      await salesApi.updateSalesSchool(editingSchool.id, {
        name: editSchoolDraft.name.trim(),
        city: editSchoolDraft.city.trim() || null,
        district: editSchoolDraft.district.trim() || null,
        director: editSchoolDraft.director.trim() || null,
        email: editSchoolDraft.email.trim() || null,
        address: editSchoolDraft.address.trim() || null,
        phone: editSchoolDraft.phone.trim() || null,
        website: editSchoolDraft.website.trim() || null,
        is_active: editSchoolDraft.is_active,
      });
      setEditingSchool(null);
      await loadSchools();
    } catch (err: any) {
      setEditSchoolError(extractApiError(err, 'Не удалось сохранить'));
    } finally {
      setEditSchoolSaving(false);
    }
  };

  const emptyContactForm = () => ({ full_name: '', position: '', phone: '', phone_extra: '', email: '', note: '' });

  useEffect(() => {
    if (!contactForm || editingContact || contactInputValue.trim().length < 2) {
      setContactSuggestions([]);
      return undefined;
    }
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setContactSuggestionsLoading(true);
      try {
        const result = await ownerWorkspaceApi.listContacts({ search: contactInputValue.trim() });
        if (!cancelled) setContactSuggestions(result.slice(0, 8));
      } catch {
        if (!cancelled) setContactSuggestions([]);
      } finally {
        if (!cancelled) setContactSuggestionsLoading(false);
      }
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [contactForm, contactInputValue, editingContact]);

  const openAddContact = () => {
    setEditingContact(null);
    setContactForm(emptyContactForm());
    setContactInputValue('');
    setContactSuggestions([]);
    setContactError('');
  };

  const openEditContact = (c: SalesSchoolContact) => {
    setEditingContact(c);
    setContactForm({ full_name: c.full_name, position: c.position || '', phone: c.phone || '', phone_extra: c.phone_extra || '', email: c.email || '', note: c.note || '' });
    setContactInputValue(c.full_name);
    setContactSuggestions([]);
    setContactError('');
  };

  const cancelContactForm = () => { setContactForm(null); setEditingContact(null); setContactInputValue(''); setContactSuggestions([]); setContactError(''); };

  const selectExistingContact = (contact: OwnerWorkspaceContact) => {
    setContactInputValue(contact.full_name);
    setContactForm((form) => form ? {
      ...form,
      full_name: contact.full_name,
      position: contact.position || '',
      phone: contact.phone ? applyPhoneMask(contact.phone) : '',
      phone_extra: '',
      email: contact.email || '',
      note: contact.comment || '',
    } : form);
    setContactSuggestions([]);
  };

  const saveContact = async () => {
    if (!editingSchool || !contactForm) return;
    if (!contactForm.full_name.trim()) { setContactError('ФИО обязательно'); return; }
    if (contactForm.phone.trim() && !isValidPhone(contactForm.phone)) { setContactError('Некорректный телефон'); return; }
    if (contactForm.phone_extra.trim() && !isValidPhone(contactForm.phone_extra)) { setContactError('Некорректный доп. номер'); return; }
    setContactSaving(true);
    setContactError('');
    try {
      const payload = {
        full_name: contactForm.full_name.trim(),
        position: contactForm.position.trim() || null,
        phone: contactForm.phone.trim() || null,
        phone_extra: contactForm.phone_extra.trim() || null,
        email: contactForm.email.trim() || null,
        note: contactForm.note.trim() || null,
      };
      if (editingContact) {
        const updated = await salesApi.updateSalesSchoolContact(editingSchool.id, editingContact.id, payload);
        setSchoolContacts(prev => prev.map(c => c.id === updated.id ? updated : c));
      } else {
        const created = await salesApi.createSalesSchoolContact(editingSchool.id, payload);
        setSchoolContacts(prev => [...prev, created]);
      }
      setContactForm(null);
      setEditingContact(null);
    } catch (err: any) {
      setContactError(extractApiError(err, 'Не удалось сохранить контакт'));
    } finally {
      setContactSaving(false);
    }
  };

  const deleteContact = async (contact: SalesSchoolContact) => {
    if (!editingSchool) return;
    if (!window.confirm(`Удалить контакт «${contact.full_name}»?`)) return;
    try {
      await salesApi.deleteSalesSchoolContact(editingSchool.id, contact.id);
      setSchoolContacts(prev => prev.filter(c => c.id !== contact.id));
    } catch (err: any) {
      setContactError(extractApiError(err, 'Не удалось удалить контакт'));
    }
  };

  const deleteSchool = async (school: SalesSchool) => {
    if (!window.confirm(`Удалить школу «${school.name}»? Это действие нельзя отменить.`)) return;
    try {
      await salesApi.deleteSalesSchool(school.id);
      await loadSchools();
    } catch (err: any) {
      setError(extractApiError(err, 'Не удалось удалить школу'));
    }
  };

  const sectionPaperSx = (section: string) => ({ p: 2, display: settingsTab === section ? 'block' : 'none' });
  const campaignSettingTitles: Record<'types' | 'formats' | 'scales', string> = {
    types: 'Тип кампании',
    formats: 'Формат кампании',
    scales: 'Масштаб',
  };

  const createCampaignSettingItem = (category: 'types' | 'formats' | 'scales') =>
    safeAction(async () => {
      const label = newCampaignSetting[category].trim();
      if (!label) return;
      await campaignsApi.createSettingItem(category, label);
      setNewCampaignSetting((prev) => ({ ...prev, [category]: '' }));
    });

  const renderCampaignSettingBlock = (
    category: 'types' | 'formats' | 'scales',
    items: CampaignDictionaryItem[] = []
  ) => (
    <Paper variant="outlined" sx={{ p: 2 }}>
      <Typography variant="h6" mb={1}>{campaignSettingTitles[category]}</Typography>
      <Box sx={{ display: 'flex', gap: 1, mb: 1, flexWrap: 'wrap' }}>
        <TextField
          size="small"
          label={`Новый пункт: ${campaignSettingTitles[category]}`}
          value={newCampaignSetting[category]}
          onChange={(e) => setNewCampaignSetting((prev) => ({ ...prev, [category]: e.target.value }))}
          sx={{ minWidth: 280 }}
        />
        <Button variant="contained" onClick={() => createCampaignSettingItem(category)}>
          Добавить
        </Button>
      </Box>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Название</TableCell>
            <TableCell>Активен</TableCell>
            <TableCell align="right">Действия</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {items.map((item) => (
            <TableRow key={item.id}>
              <TableCell>{item.label}</TableCell>
              <TableCell>
                <Switch
                  checked={item.is_active}
                  onChange={(e) => safeAction(() => campaignsApi.updateSettingItem(category, item.id, { is_active: e.target.checked }))}
                />
              </TableCell>
              <TableCell align="right">
                <Button color="error" onClick={() => safeAction(() => campaignsApi.deleteSettingItem(category, item.id))}>
                  Удалить
                </Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Paper>
  );

  const importSchools = async () => {
    if (!schoolImportFile) return;
    try {
      const result = await salesApi.importSalesSchools(schoolImportFile);
      setSchoolImportResult(result);
      setSchoolImportFile(null);
      setError('');
      setSchoolPage(0);
      setSchoolSearch('');
      await loadSchools('', 0);
    } catch (err: any) {
      setError(extractApiError(err, 'Не удалось импортировать школы'));
    }
  };

  const exportSchools = async () => {
    try {
      const blob = await salesApi.exportSalesSchools();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'schools.csv';
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err: any) {
      setError(extractApiError(err, 'Не удалось экспортировать школы'));
    }
  };

  return (
    <Layout>
      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError('')}>
          {error}
        </Alert>
      )}

      <Paper sx={{ mb: 2 }}>
        <Tabs
          value={settingsTab}
          onChange={(_, value) => {
            setSettingsTab(value);
            navigate(`/admin/settings?tab=${value}`, { replace: true });
          }}
          variant="scrollable"
          scrollButtons="auto"
        >
          <Tab value="schools" label="Школы" />
          <Tab value="questionnaires" label="Анкеты" />
          <Tab value="cities" label="Города" />
          <Tab value="learningLinks" label="Ссылки на обучение" />
          <Tab value="paymentLinks" label="Ссылки для оплаты" />
          <Tab value="classes" label="Классы" />
          <Tab value="b2b" label="Районы" />
          <Tab value="schoolWork" label="Работа со школами" />
          <Tab value="finance" label="Финансы" />
          {canAccessTrainerRates ? <Tab value="trainerRates" label="Ставки тренеров" /> : null}
          <Tab value="leads" label="Лиды" />
          <Tab value="tasks" label="Задачи" />
          <Tab value="ownerWorkspace" label="Таск трекер" />
          <Tab value="pwa" label="PWA" />
          {canAccessPersons ? <Tab value="persons" label="Реестр Person" /> : null}
          <Tab value="templates" label="Шаблоны" />
          <Tab value="integrations" label="Интеграции" />
          <Tab value="programMakeup" label="Совместимость отработок" />
          <Tab value="notes" label="Заметки" />
          <Tab value="studentPortal" label="Кабинет ученика" />
        </Tabs>
      </Paper>

      <Stack spacing={2}>
        <Paper sx={sectionPaperSx('cities')}>
          <Typography variant="h6" mb={1}>Города</Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1, flexWrap: 'wrap' }}>
            <TextField
              size="small"
              label="Новый город "
              value={newCity}
              onChange={(e) => setNewCity(e.target.value)}
            />
            <Button
              variant="contained"
              onClick={() => safeAction(async () => {
                if (!newCity.trim()) return;
                await salesApi.createSalesCity(newCity.trim());
                setNewCity('');
              })}
            >
              Добавить
            </Button>
          </Box>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название</TableCell>
                <TableCell>Активен</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {cities.map((c) => (
                <TableRow key={c.id}>
                  <TableCell>{c.name}</TableCell>
                  <TableCell>
                    <Switch
                      checked={c.is_active}
                      onChange={(e) => safeAction(() => salesApi.updateSalesCity(c.id, { is_active: e.target.checked }))}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('learningLinks')}>
          <Typography variant="h6" mb={1}>Ссылки на обучение</Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1, flexWrap: 'wrap' }}>
            <TextField
              size="small"
              label="Название"
              value={newLearningLinkName}
              onChange={(e) => setNewLearningLinkName(e.target.value)}
            />
            <TextField
              size="small"
              label="Ссылка"
              value={newLearningLinkUrl}
              onChange={(e) => setNewLearningLinkUrl(e.target.value)}
              sx={{ minWidth: 320 }}
            />
            <Button
              variant="contained"
              onClick={() =>
                safeAction(async () => {
                  const name = newLearningLinkName.trim();
                  const url = newLearningLinkUrl.trim();
                  if (!name || !url) return;
                  const next = [...learningLinks, { id: '', name, url }];
                  const res = await settingsApi.setLearningLinks(next);
                  setLearningLinks(res.items);
                  setNewLearningLinkName('');
                  setNewLearningLinkUrl('');
                })
              }
            >
              Добавить
            </Button>
          </Box>
          {learningLinks.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              Пока нет ни одной ссылки.
            </Typography>
          ) : (
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Название</TableCell>
                  <TableCell>Ссылка</TableCell>
                  <TableCell width={160} />
                </TableRow>
              </TableHead>
              <TableBody>
                {learningLinks.map((link) => (
                  <TableRow key={link.id}>
                    {editingLearningLinkId === link.id ? (
                      <>
                        <TableCell>
                          <TextField
                            size="small"
                            value={editingLearningLinkName}
                            onChange={(e) => setEditingLearningLinkName(e.target.value)}
                          />
                        </TableCell>
                        <TableCell>
                          <TextField
                            size="small"
                            fullWidth
                            value={editingLearningLinkUrl}
                            onChange={(e) => setEditingLearningLinkUrl(e.target.value)}
                          />
                        </TableCell>
                        <TableCell align="right">
                          <Button
                            size="small"
                            onClick={() =>
                              safeAction(async () => {
                                const name = editingLearningLinkName.trim();
                                const url = editingLearningLinkUrl.trim();
                                if (!name || !url) return;
                                const next = learningLinks.map((l) =>
                                  l.id === link.id ? { ...l, name, url } : l
                                );
                                const res = await settingsApi.setLearningLinks(next);
                                setLearningLinks(res.items);
                                setEditingLearningLinkId(null);
                              })
                            }
                          >
                            Сохранить
                          </Button>
                          <Button size="small" onClick={() => setEditingLearningLinkId(null)}>
                            Отмена
                          </Button>
                        </TableCell>
                      </>
                    ) : (
                      <>
                        <TableCell>{link.name}</TableCell>
                        <TableCell>
                          <a href={link.url} target="_blank" rel="noopener noreferrer">
                            {link.url}
                          </a>
                        </TableCell>
                        <TableCell align="right">
                          <Tooltip title={copiedLearningLinkId === link.id ? 'Скопировано' : 'Скопировать ссылку'}>
                            <IconButton
                              size="small"
                              onClick={async () => {
                                try {
                                  await navigator.clipboard.writeText(link.url);
                                  setCopiedLearningLinkId(link.id);
                                  setTimeout(() => setCopiedLearningLinkId(null), 1500);
                                } catch {
                                  /* clipboard unavailable */
                                }
                              }}
                            >
                              <ContentCopyIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                          <IconButton
                            size="small"
                            onClick={() => {
                              setEditingLearningLinkId(link.id);
                              setEditingLearningLinkName(link.name);
                              setEditingLearningLinkUrl(link.url);
                            }}
                          >
                            <EditIcon fontSize="small" />
                          </IconButton>
                          <IconButton
                            size="small"
                            color="error"
                            onClick={() =>
                              safeAction(async () => {
                                const next = learningLinks.filter((l) => l.id !== link.id);
                                const res = await settingsApi.setLearningLinks(next);
                                setLearningLinks(res.items);
                              })
                            }
                          >
                            <DeleteIcon fontSize="small" />
                          </IconButton>
                        </TableCell>
                      </>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Paper>

        <Paper sx={sectionPaperSx('paymentLinks')}>
          <Typography variant="h6" mb={1}>Ссылки для оплаты</Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1, flexWrap: 'wrap' }}>
            <TextField
              size="small"
              label="Название"
              value={newPaymentLinkName}
              onChange={(e) => setNewPaymentLinkName(e.target.value)}
            />
            <TextField
              size="small"
              label="Ссылка"
              value={newPaymentLinkUrl}
              onChange={(e) => setNewPaymentLinkUrl(e.target.value)}
              sx={{ minWidth: 320 }}
            />
            <Button
              variant="contained"
              onClick={() =>
                safeAction(async () => {
                  const name = newPaymentLinkName.trim();
                  const url = newPaymentLinkUrl.trim();
                  if (!name || !url) return;
                  const next = [...paymentLinks, { id: '', name, url }];
                  const res = await settingsApi.setPaymentLinks(next);
                  setPaymentLinks(res.items);
                  setNewPaymentLinkName('');
                  setNewPaymentLinkUrl('');
                })
              }
            >
              Добавить
            </Button>
          </Box>
          {paymentLinks.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              Пока нет ни одной ссылки.
            </Typography>
          ) : (
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Название</TableCell>
                  <TableCell>Ссылка</TableCell>
                  <TableCell width={160} />
                </TableRow>
              </TableHead>
              <TableBody>
                {paymentLinks.map((link) => (
                  <TableRow key={link.id}>
                    {editingPaymentLinkId === link.id ? (
                      <>
                        <TableCell>
                          <TextField
                            size="small"
                            value={editingPaymentLinkName}
                            onChange={(e) => setEditingPaymentLinkName(e.target.value)}
                          />
                        </TableCell>
                        <TableCell>
                          <TextField
                            size="small"
                            fullWidth
                            value={editingPaymentLinkUrl}
                            onChange={(e) => setEditingPaymentLinkUrl(e.target.value)}
                          />
                        </TableCell>
                        <TableCell align="right">
                          <Button
                            size="small"
                            onClick={() =>
                              safeAction(async () => {
                                const name = editingPaymentLinkName.trim();
                                const url = editingPaymentLinkUrl.trim();
                                if (!name || !url) return;
                                const next = paymentLinks.map((l) =>
                                  l.id === link.id ? { ...l, name, url } : l
                                );
                                const res = await settingsApi.setPaymentLinks(next);
                                setPaymentLinks(res.items);
                                setEditingPaymentLinkId(null);
                              })
                            }
                          >
                            Сохранить
                          </Button>
                          <Button size="small" onClick={() => setEditingPaymentLinkId(null)}>
                            Отмена
                          </Button>
                        </TableCell>
                      </>
                    ) : (
                      <>
                        <TableCell>{link.name}</TableCell>
                        <TableCell>
                          <a href={link.url} target="_blank" rel="noopener noreferrer">
                            {link.url}
                          </a>
                        </TableCell>
                        <TableCell align="right">
                          <Tooltip title={copiedPaymentLinkId === link.id ? 'Скопировано' : 'Скопировать ссылку'}>
                            <IconButton
                              size="small"
                              onClick={async () => {
                                try {
                                  await navigator.clipboard.writeText(link.url);
                                  setCopiedPaymentLinkId(link.id);
                                  setTimeout(() => setCopiedPaymentLinkId(null), 1500);
                                } catch {
                                  /* clipboard unavailable */
                                }
                              }}
                            >
                              <ContentCopyIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                          <IconButton
                            size="small"
                            onClick={() => {
                              setEditingPaymentLinkId(link.id);
                              setEditingPaymentLinkName(link.name);
                              setEditingPaymentLinkUrl(link.url);
                            }}
                          >
                            <EditIcon fontSize="small" />
                          </IconButton>
                          <IconButton
                            size="small"
                            color="error"
                            onClick={() =>
                              safeAction(async () => {
                                const next = paymentLinks.filter((l) => l.id !== link.id);
                                const res = await settingsApi.setPaymentLinks(next);
                                setPaymentLinks(res.items);
                              })
                            }
                          >
                            <DeleteIcon fontSize="small" />
                          </IconButton>
                        </TableCell>
                      </>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Paper>

        {canAccessPersons ? (
          <Paper sx={sectionPaperSx('persons')}>
            <PersonRegistryContent personPathBase="/admin/settings?tab=persons" />
          </Paper>
        ) : null}

        <Paper sx={sectionPaperSx('pwa')}>
          <PwaSettingsSection />
        </Paper>

        <Paper sx={sectionPaperSx('questionnaires')}>
          <StudentQuestionnairesSettingsSection />
        </Paper>

        <Paper sx={sectionPaperSx('leads')}>
          <Typography variant="h6" mb={1}>Причины отказа (этап «Отказали»)</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Справочник причин отказа, которые выбираются в попапе при переносе лида на этап «Отказали».
          </Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1, flexWrap: 'wrap' }}>
            <TextField
              size="small"
              label="Новая причина отказа"
              value={newRefusedReason}
              onChange={(e) => setNewRefusedReason(e.target.value)}
              sx={{ minWidth: 260 }}
            />
            <Button
              variant="contained"
              onClick={() =>
                safeAction(async () => {
                  const name = newRefusedReason.trim();
                  if (!name) return;
                  const items = Array.from(new Set([...refusedReasons, name]));
                  const res = await settingsApi.setRefusedReasons(items);
                  setRefusedReasons(res.items);
                  setNewRefusedReason('');
                })
              }
            >
              Добавить
            </Button>
          </Box>
          {refusedReasons.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              Пока нет ни одной причины. В этом случае в попапе используется встроенный список по умолчанию.
            </Typography>
          ) : (
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Причина</TableCell>
                  <TableCell width={120} />
                </TableRow>
              </TableHead>
              <TableBody>
                {refusedReasons.map((reason) => (
                  <TableRow key={reason}>
                    <TableCell>{reason}</TableCell>
                    <TableCell align="right">
                      <Button
                        size="small"
                        color="error"
                        onClick={() =>
                          safeAction(async () => {
                            const next = refusedReasons.filter((x) => x !== reason);
                            const res = await settingsApi.setRefusedReasons(next);
                            setRefusedReasons(res.items);
                          })
                        }
                      >
                        Удалить
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Paper>

        <Paper sx={sectionPaperSx('leads')}>
          <Typography variant="h6" mb={1}>Этапы воронки лидов</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Колонки канбана «Лиды». Можно переименовать, поменять порядок перетаскиванием, а также
            перераспределить статусы лида между колонками. Каждый статус должен быть закреплён ровно
            за одной колонкой; «основной» статус — тот, что проставляется при ручном переносе лида в
            колонку.
          </Typography>
          {pipelineStagesError && (
            <Alert severity="error" sx={{ mb: 2 }} onClose={() => setPipelineStagesError('')}>
              {pipelineStagesError}
            </Alert>
          )}
          {pipelineUnassignedStatuses.length > 0 && (
            <Alert severity="warning" sx={{ mb: 2 }}>
              Не назначены колонкам: {pipelineUnassignedStatuses.map((s) => leadStatusLabels[s]).join(', ')}
            </Alert>
          )}
          <DndContext
            sensors={pipelineDndSensors}
            collisionDetection={closestCenter}
            onDragEnd={handlePipelineStagesDragEnd}
          >
            <SortableContext
              items={pipelineStageDraft.map((c) => c.key)}
              strategy={verticalListSortingStrategy}
            >
              {pipelineStageDraft.map((col, idx) => {
                const columnStatuses = [col.primary_status, ...col.grouped_statuses].filter(Boolean) as LeadStatus[];
                return (
                  <SortableStageRow key={col.key} id={col.key}>
                    <Stack direction="row" spacing={1.5} alignItems="center" flexWrap="wrap" useFlexGap>
                      <TextField
                        size="small"
                        label="Название"
                        value={col.label}
                        onChange={(e) => handlePipelineLabelChange(idx, e.target.value)}
                        sx={{ minWidth: 200 }}
                      />
                      <TextField
                        size="small"
                        label="Цвет"
                        type="color"
                        value={col.color || '#9e9e9e'}
                        onChange={(e) => handlePipelineColorChange(idx, e.target.value)}
                        sx={{ width: 90 }}
                      />
                      <FormControl size="small" sx={{ minWidth: 260 }}>
                        <InputLabel>Статусы в колонке</InputLabel>
                        <Select
                          multiple
                          label="Статусы в колонке"
                          value={columnStatuses}
                          onChange={(e) =>
                            handlePipelineColumnStatusesChange(idx, e.target.value as LeadStatus[])
                          }
                          renderValue={(selected) =>
                            (selected as LeadStatus[]).map((s) => leadStatusLabels[s]).join(', ')
                          }
                        >
                          {ALL_LEAD_STATUSES.map((st) => {
                            const ownerIdx = pipelineAssignedStatusColumn[st];
                            const ownedByOther = ownerIdx !== undefined && ownerIdx !== idx;
                            return (
                              <MenuItem key={st} value={st}>
                                {leadStatusLabels[st]}
                                {ownedByOther && ` (заберётся из «${pipelineStageDraft[ownerIdx].label}»)`}
                              </MenuItem>
                            );
                          })}
                        </Select>
                      </FormControl>
                      {columnStatuses.length > 1 && (
                        <FormControl size="small" sx={{ minWidth: 200 }}>
                          <InputLabel>Основной статус</InputLabel>
                          <Select
                            label="Основной статус"
                            value={col.primary_status}
                            onChange={(e) => handlePipelinePrimaryStatusChange(idx, e.target.value as LeadStatus)}
                          >
                            {columnStatuses.map((st) => (
                              <MenuItem key={st} value={st}>
                                {leadStatusLabels[st]}
                              </MenuItem>
                            ))}
                          </Select>
                        </FormControl>
                      )}
                      <Button
                        size="small"
                        color="error"
                        onClick={() => handlePipelineRemoveColumn(idx)}
                      >
                        Удалить колонку
                      </Button>
                    </Stack>
                  </SortableStageRow>
                );
              })}
            </SortableContext>
          </DndContext>
          <Stack direction="row" spacing={1.5} sx={{ mt: 1 }}>
            <Button variant="outlined" onClick={handlePipelineAddColumn}>
              Добавить колонку
            </Button>
            <Button
              variant="contained"
              disabled={pipelineStagesInvalid || pipelineStagesSaving}
              onClick={handleSavePipelineStages}
            >
              {pipelineStagesSaving ? 'Сохранение…' : 'Сохранить этапы'}
            </Button>
          </Stack>
        </Paper>

        <Paper sx={sectionPaperSx('schools')}>
          <Typography variant="h6" mb={1}>Школы</Typography>
          <NewSchoolForm
            onAdd={async (data) => {
              await salesApi.createSalesSchool({
                name: data.name.trim(),
                city: data.city.trim() || null,
                district: data.district.trim() || null,
                director: data.director.trim() || null,
                email: data.email.trim() || null,
                address: data.address.trim() || null,
                phone: data.phone.trim() || null,
                website: data.website.trim() || null,
              });
              setSchoolImportResult(null);
              await loadSchools(schoolSearch, schoolPage, schoolCity);
            }}
          />
          <Stack direction="row" gap={1} flexWrap="wrap" sx={{ mb: 1 }}>
            <Button variant="outlined" component="label">
              Импорт CSV/XLSX
              <input
                hidden
                type="file"
                accept=".csv,.xlsx"
                onChange={(e) => setSchoolImportFile(e.target.files?.[0] ?? null)}
              />
            </Button>
            <Button variant="outlined" onClick={importSchools} disabled={!schoolImportFile}>
              Загрузить
            </Button>
            <Button variant="outlined" onClick={exportSchools}>
              Экспорт CSV
            </Button>
            {schoolImportFile && (
              <Typography variant="body2" color="text.secondary" sx={{ alignSelf: 'center' }}>
                {schoolImportFile.name}
              </Typography>
            )}
          </Stack>
          {schoolImportResult && (
            <Alert severity={schoolImportResult.errors.length ? 'warning' : 'success'} sx={{ mb: 1 }}>
              Создано: {schoolImportResult.created}. Обновлено: {schoolImportResult.updated}. Пропущено: {schoolImportResult.skipped}.
              {schoolImportResult.errors.length > 0 && ` Ошибки: ${schoolImportResult.errors.join('; ')}`}
            </Alert>
          )}
          <Box sx={{ display: 'flex', gap: 1, mb: 1, alignItems: 'center' }}>
            <SchoolSearchField
              onSearch={(q) => {
                setSchoolSearch(q);
                setSchoolPage(0);
                loadSchools(q, 0);
              }}
            />
            <FormControl size="small" sx={{ minWidth: 180 }}>
              <InputLabel id="school-city-filter-label">Город</InputLabel>
              <Select
                labelId="school-city-filter-label"
                value={schoolCity}
                label="Город"
                onChange={(e) => {
                  const city = e.target.value;
                  setSchoolCity(city);
                  setSchoolPage(0);
                  loadSchools(schoolSearch, 0, city);
                }}
              >
                <MenuItem value="">Все города</MenuItem>
                <MenuItem value="__empty__">Без города</MenuItem>
                {cities.filter((city) => city.is_active).map((city) => (
                  <MenuItem key={city.id} value={city.name}>{city.name}</MenuItem>
                ))}
              </Select>
            </FormControl>
            <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: 'nowrap' }}>
              Показано: {schools.length}{schools.length === SCHOOL_PAGE_SIZE ? '+' : ''}
            </Typography>
            <Button size="small" variant="outlined" disabled={schoolPage === 0} onClick={() => { const p = schoolPage - 1; setSchoolPage(p); loadSchools(schoolSearch, p, schoolCity); }}>←</Button>
            <Typography variant="body2" sx={{ whiteSpace: 'nowrap' }}>стр. {schoolPage + 1}</Typography>
            <Button size="small" variant="outlined" disabled={schools.length < SCHOOL_PAGE_SIZE} onClick={() => { const p = schoolPage + 1; setSchoolPage(p); loadSchools(schoolSearch, p, schoolCity); }}>→</Button>
          </Box>
          <Box sx={{ overflowX: 'auto' }}>
            <Table size="small" sx={{ minWidth: 900, '& .MuiTableCell-root': { fontSize: '0.75rem', py: 0.5, px: 1 } }}>
              <TableHead>
                <TableRow>
                  <TableCell sx={{ minWidth: 180, maxWidth: 240 }}>Название</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>Город</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>Район</TableCell>
                  <TableCell sx={{ minWidth: 130, maxWidth: 180 }}>Директор/ИО</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>Почта</TableCell>
                  <TableCell sx={{ minWidth: 120, maxWidth: 180 }}>Адрес</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>Телефон</TableCell>
                  <TableCell sx={{ minWidth: 130, maxWidth: 180 }}>Сайт</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>Активна</TableCell>
                  <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>Действия</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {schools.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell sx={{ maxWidth: 240, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={s.name}>{s.name}</TableCell>
                    <TableCell sx={{ whiteSpace: 'nowrap' }}>{s.city || '—'}</TableCell>
                    <TableCell sx={{ whiteSpace: 'nowrap' }}>{s.district || '—'}</TableCell>
                    <TableCell sx={{ maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={s.director || ''}>{s.director || '—'}</TableCell>
                    <TableCell sx={{ whiteSpace: 'nowrap' }}>{s.email || '—'}</TableCell>
                    <TableCell sx={{ maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={s.address || ''}>{s.address || '—'}</TableCell>
                    <TableCell sx={{ whiteSpace: 'nowrap' }}>{s.phone || '—'}</TableCell>
                    <TableCell sx={{ maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={s.website || ''}>
                      {s.website ? (
                        <a href={/^https?:\/\//.test(s.website) ? s.website : `https://${s.website}`} target="_blank" rel="noopener noreferrer">
                          {s.website}
                        </a>
                      ) : '—'}
                    </TableCell>
                    <TableCell>
                      <Switch
                        checked={s.is_active}
                        onChange={(e) => safeAction(() => salesApi.updateSalesSchool(s.id, { is_active: e.target.checked }))}
                      />
                    </TableCell>
                    <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>
                      <Tooltip title="Редактировать">
                        <IconButton size="small" onClick={() => openEditSchool(s)}>
                          <EditIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                      <Tooltip title="Удалить">
                        <IconButton size="small" color="error" onClick={() => deleteSchool(s)}>
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Box>
        </Paper>

        <Paper sx={sectionPaperSx('classes')}>
          <Typography variant="h6" mb={1}>Классы</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Справочник классов для выбора при создании/редактировании лидов (например: 1, 2, 7А, 10Б).
          </Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1 }}>
            <TextField
              size="small"
              label="Новый класс"
              value={newClass}
              onChange={(e) => setNewClass(e.target.value)}
            />
            <Button
              variant="contained"
              onClick={() => safeAction(async () => {
                if (!newClass.trim()) return;
                await salesApi.createSalesClass(newClass.trim());
                setNewClass('');
              })}
            >
              Добавить
            </Button>
          </Box>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название</TableCell>
                <TableCell>Активен</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {classes.map((c) => (
                <TableRow key={c.id}>
                  <TableCell>{c.name}</TableCell>
                  <TableCell>
                    <Switch
                      checked={c.is_active}
                      onChange={(e) => safeAction(() => salesApi.updateSalesClass(c.id, { is_active: e.target.checked }))}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('b2b')}>
          <Typography variant="h6" mb={1}>Районы (B2B)</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Список районов для выбора во вкладке «Новая B2B школа».
          </Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1, flexWrap: 'wrap' }}>
            <TextField
              size="small"
              label="Новый район"
              value={newDistrict}
              onChange={(e) => setNewDistrict(e.target.value)}
            />
            <Button
              variant="contained"
              onClick={() =>
                safeAction(async () => {
                  const name = newDistrict.trim();
                  if (!name) return;
                  const items = Array.from(new Set([name, ...b2bDistricts]));
                  const res = await settingsApi.setB2BDistricts(items);
                  setB2bDistricts(res.items);
                  setNewDistrict('');
                })
              }
            >
              Добавить
            </Button>
          </Box>
          {b2bDistricts.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              Пока нет ни одного района.
            </Typography>
          ) : (
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>Название района</TableCell>
                  <TableCell width={120} />
                </TableRow>
              </TableHead>
              <TableBody>
                {b2bDistricts.map((d) => (
                  <TableRow key={d}>
                    <TableCell>{d}</TableCell>
                    <TableCell align="right">
                      <Button
                        size="small"
                        color="error"
                        onClick={() =>
                          safeAction(async () => {
                            const next = b2bDistricts.filter((x) => x !== d);
                            const res = await settingsApi.setB2BDistricts(next);
                            setB2bDistricts(res.items);
                          })
                        }
                      >
                        Удалить
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Paper>

        <Paper sx={sectionPaperSx('schoolWork')}>
          <Typography variant="h6" mb={1}>Работа со школами</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Справочники для создания кампаний на странице «Работа со школами».
          </Typography>
          <Stack spacing={2}>
            {renderCampaignSettingBlock('types', campaignSettings?.types)}
            {renderCampaignSettingBlock('formats', campaignSettings?.formats)}
            {renderCampaignSettingBlock('scales', campaignSettings?.scales)}
          </Stack>
        </Paper>

        <Paper sx={sectionPaperSx('finance')}>
          <Typography variant="h6" mb={1}>Абонементы для счетов</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Здесь можно завести типовые абонементы, которые потом будут использоваться при создании счетов ученика.
          </Typography>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ mb: 2 }}>
            <TextField
              size="small"
              label="Наименование абонемента"
              value={newAbonement.name}
              onChange={(e) => setNewAbonement((prev) => ({ ...prev, name: e.target.value }))}
              sx={{ flex: 2 }}
            />
            <FormControl size="small" sx={{ minWidth: 160 }}>
              <InputLabel>Формат абонемента</InputLabel>
              <Select
                label="Формат абонемента"
                value={newAbonement.abonement_format}
                onChange={(e) =>
                  setNewAbonement((prev) => ({
                    ...prev,
                    abonement_format: (e.target.value || '') as '' | AbonementFormat,
                  }))
                }
              >
                <MenuItem value="">Не указан</MenuItem>
                <MenuItem value="individual">{ABONEMENT_FORMAT_LABELS.individual}</MenuItem>
                <MenuItem value="package">{ABONEMENT_FORMAT_LABELS.package}</MenuItem>
                <MenuItem value="group">{ABONEMENT_FORMAT_LABELS.group}</MenuItem>
              </Select>
            </FormControl>
            <TextField
              size="small"
              label="Сумма (₽)"
              type="number"
              value={newAbonement.price}
              onChange={(e) =>
                setNewAbonement((prev) => ({
                  ...prev,
                  price: e.target.value === '' ? '' : Number(e.target.value),
                }))
              }
              sx={{ flex: 1 }}
              inputProps={{ min: 0, step: 0.01 }}
            />
            <Button
              variant="contained"
              startIcon={<AddIcon />}
              onClick={() =>
                safeAction(async () => {
                  if (!newAbonement.name.trim()) return;
                  await abonementsApi.create({
                    name: newAbonement.name.trim(),
                    price: newAbonement.price === '' ? 0 : Number(newAbonement.price),
                    discount_type: 'none',
                    discount_value: 0,
                    abonement_format: newAbonement.abonement_format || undefined,
                  });
                  setNewAbonement({ name: '', price: '', abonement_format: '' });
                })
              }
            >
              Создать
            </Button>
          </Stack>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Наименование</TableCell>
                <TableCell>Формат</TableCell>
                <TableCell>Сумма</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {abonements.map((a) => (
                <TableRow key={a.id}>
                  <TableCell>{a.name}</TableCell>
                  <TableCell>{a.abonement_format ? ABONEMENT_FORMAT_LABELS[a.abonement_format] : '—'}</TableCell>
                  <TableCell>{a.price.toFixed(2)} ₽</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('finance')}>
          <Typography variant="h6" mb={1}>Шаблоны счетов</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Название и формат счёта (Групповой / Индивидуальный) для использования при создании счетов учеников.
          </Typography>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ mb: 2 }}>
            <TextField
              size="small"
              label="Название счёта"
              value={newAccountTemplate.name}
              onChange={(e) => setNewAccountTemplate((prev) => ({ ...prev, name: e.target.value }))}
              sx={{ flex: 2 }}
            />
            <FormControl size="small" sx={{ minWidth: 180 }}>
              <InputLabel>Формат счёта</InputLabel>
              <Select
                label="Формат счёта"
                value={newAccountTemplate.format}
                onChange={(e) =>
                  setNewAccountTemplate((prev) => ({
                    ...prev,
                    format: (e.target.value || '') as '' | 'group' | 'individual',
                  }))
                }
              >
                <MenuItem value="">Не выбран</MenuItem>
                <MenuItem value="group">Групповой</MenuItem>
                <MenuItem value="individual">Индивидуальный</MenuItem>
              </Select>
            </FormControl>
            <Button
              variant="contained"
              startIcon={<AddIcon />}
              onClick={() =>
                safeAction(async () => {
                  if (!newAccountTemplate.name.trim() || !newAccountTemplate.format) return;
                  await salesApi.createAccountTemplate({
                    name: newAccountTemplate.name.trim(),
                    format: newAccountTemplate.format,
                  });
                  setNewAccountTemplate({ name: '', format: '' });
                })
              }
              disabled={!newAccountTemplate.name.trim() || !newAccountTemplate.format}
            >
              Создать
            </Button>
          </Stack>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название счёта</TableCell>
                <TableCell>Формат</TableCell>
                <TableCell align="right">Действия</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {accountTemplates.map((t) => (
                <TableRow key={t.id}>
                  <TableCell>{t.name}</TableCell>
                  <TableCell>{t.format === 'group' ? 'Групповой' : 'Индивидуальный'}</TableCell>
                  <TableCell align="right">
                    <Button
                      size="small"
                      color="error"
                      onClick={() => safeAction(() => salesApi.deleteAccountTemplate(t.id))}
                    >
                      Удалить
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('finance')}>
          <Typography variant="h6" mb={1}>Проекты</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Проекты (цели) для разбивки операций в журнале и ручных записях.
          </Typography>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ mb: 2 }}>
            <TextField
              size="small"
              label="Название проекта"
              value={newFinanceTarget.name}
              onChange={(e) => setNewFinanceTarget((prev) => ({ ...prev, name: e.target.value }))}
              sx={{ flex: 2 }}
            />
            <TextField
              size="small"
              label="Код (латиница, без пробелов)"
              value={newFinanceTarget.code}
              onChange={(e) => setNewFinanceTarget((prev) => ({ ...prev, code: e.target.value }))}
              sx={{ flex: 1 }}
            />
            <Button
              variant="contained"
              startIcon={<AddIcon />}
              disabled={!newFinanceTarget.name.trim() || !newFinanceTarget.code.trim()}
              onClick={() =>
                safeAction(async () => {
                  if (!newFinanceTarget.name.trim() || !newFinanceTarget.code.trim()) return;
                  await financeApi.createTarget({
                    name: newFinanceTarget.name.trim(),
                    code: newFinanceTarget.code.trim(),
                  });
                  setNewFinanceTarget({ name: '', code: '' });
                })
              }
            >
              Создать
            </Button>
          </Stack>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название</TableCell>
                <TableCell>Код</TableCell>
                <TableCell align="right">Действия</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {financeTargets.map((t) => (
                <TableRow key={t.id}>
                  <TableCell>{t.name}</TableCell>
                  <TableCell>{t.code}</TableCell>
                  <TableCell align="right">
                    <Button
                      size="small"
                      color="error"
                      onClick={() => safeAction(() => financeApi.deleteTarget(t.id))}
                    >
                      Удалить
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
              {financeTargets.length === 0 && (
                <TableRow>
                  <TableCell colSpan={3} align="center">
                    <Typography variant="body2" color="text.secondary">Нет проектов</Typography>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('finance')}>
          <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
            <Box>
              <Typography variant="h6">Шаблоны финансовых моделей</Typography>
              <Typography variant="body2" color="text.secondary">
                Предустановленный набор статей и метрик, применяемый при создании финансовой модели.
              </Typography>
            </Box>
            <Button
              startIcon={<AddIcon />}
              variant="contained"
              size="small"
              onClick={() => {
                setEditingTemplate(null);
                setTemplateName('');
                setTemplateKey('');
                setTemplateArticles([]);
                setTemplateMetrics([]);
                setTemplateDialogOpen(true);
              }}
            >
              Шаблон
            </Button>
          </Stack>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название</TableCell>
                <TableCell>Ключ</TableCell>
                <TableCell>Тип</TableCell>
                <TableCell align="center">Статьи</TableCell>
                <TableCell align="center">Метрики</TableCell>
                <TableCell align="right">Действия</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {financeTemplates.map((tmpl) => (
                <TableRow key={tmpl.id}>
                  <TableCell>{tmpl.name}</TableCell>
                  <TableCell><Typography variant="body2" fontFamily="monospace">{tmpl.key}</Typography></TableCell>
                  <TableCell>
                    {tmpl.is_system
                      ? <Chip label="Системный" size="small" icon={<LockIcon />} />
                      : <Chip label="Пользовательский" size="small" variant="outlined" />}
                  </TableCell>
                  <TableCell align="center">{countArticles(tmpl.articles_json)}</TableCell>
                  <TableCell align="center">{tmpl.metrics_json.length}</TableCell>
                  <TableCell align="right">
                    <Tooltip title="Редактировать">
                      <IconButton
                        size="small"
                        onClick={() => {
                          setEditingTemplate(tmpl);
                          setTemplateName(tmpl.name);
                          setTemplateKey(tmpl.key);
                          setTemplateArticles(JSON.parse(JSON.stringify(tmpl.articles_json)));
                          setTemplateMetrics(JSON.parse(JSON.stringify(tmpl.metrics_json)));
                          setTemplateDialogOpen(true);
                        }}
                      >
                        <EditIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                    <Tooltip title={tmpl.is_system ? 'Системный шаблон нельзя удалить' : 'Удалить'}>
                      <span>
                        <IconButton
                          size="small"
                          color="error"
                          disabled={tmpl.is_system}
                          onClick={() => safeAction(async () => {
                            if (!window.confirm(`Удалить шаблон "${tmpl.name}"?`)) return;
                            await financeApi.deleteModelTemplate(tmpl.id);
                            setFinanceTemplates((prev) => prev.filter((t) => t.id !== tmpl.id));
                          })}
                        >
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </span>
                    </Tooltip>
                  </TableCell>
                </TableRow>
              ))}
              {financeTemplates.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} align="center">
                    <Typography variant="body2" color="text.secondary">Нет шаблонов</Typography>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('finance')}>
          <Typography variant="h6" mb={1}>Счета для импорта</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Список банковских счетов, доступных для выбора при импорте CSV/XLSX в журнале операций.
          </Typography>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ mb: 2 }}>
            <TextField
              size="small"
              label="Название счёта"
              value={newImportAccount.name}
              onChange={(e) => setNewImportAccount((prev) => ({
                ...prev,
                name: e.target.value,
                code: transliterate(e.target.value),
              }))}
              sx={{ flex: 2 }}
            />
            <TextField
              size="small"
              label="Код (латиница)"
              value={newImportAccount.code}
              helperText="Авто из названия"
              onChange={(e) => setNewImportAccount((prev) => ({ ...prev, code: e.target.value }))}
              sx={{ flex: 1 }}
            />
            <Button
              variant="contained"
              startIcon={<AddIcon />}
              disabled={!newImportAccount.name.trim() || !newImportAccount.code.trim()}
              onClick={() =>
                safeAction(async () => {
                  if (!newImportAccount.name.trim() || !newImportAccount.code.trim()) return;
                  await financeApi.createImportAccount({
                    name: newImportAccount.name.trim(),
                    code: newImportAccount.code.trim(),
                    owner_scope: 'business',
                  });
                  setNewImportAccount({ name: '', code: '' });
                })
              }
            >
              Создать
            </Button>
          </Stack>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название</TableCell>
                <TableCell>Код</TableCell>
                <TableCell align="right">Действия</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {importAccounts.map((a) => (
                <TableRow key={a.id}>
                  <TableCell>{a.name}</TableCell>
                  <TableCell>{a.code}</TableCell>
                  <TableCell align="right">
                    <Button
                      size="small"
                      color="error"
                      onClick={() => safeAction(() => financeApi.deleteImportAccount(a.id))}
                    >
                      Удалить
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
              {importAccounts.length === 0 && (
                <TableRow>
                  <TableCell colSpan={3} align="center">
                    <Typography variant="body2" color="text.secondary">Нет счетов</Typography>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('integrations')}>
          <Typography variant="h6" mb={1}>Точка Банк — ручной импорт платежей</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Загружает выписку за период и зачисляет входящие платежи на счета учеников по совпадению ФИО плательщика с родителем в карточке. Авто-импорт раз в 10 мин берёт только последние 3 дня; здесь можно указать любой период.
          </Typography>
          <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', flexWrap: 'wrap', mb: 2 }}>
            <TextField
              size="small"
              label="Дата с"
              type="date"
              value={tochkaDateFrom}
              onChange={(e) => setTochkaDateFrom(e.target.value)}
              InputLabelProps={{ shrink: true }}
            />
            <TextField
              size="small"
              label="Дата по"
              type="date"
              value={tochkaDateTo}
              onChange={(e) => setTochkaDateTo(e.target.value)}
              InputLabelProps={{ shrink: true }}
            />
            <Button
              variant="contained"
              disabled={!tochkaDateFrom || !tochkaDateTo || tochkaImportLoading}
              onClick={async () => {
                setTochkaImportResult(null);
                setTochkaImportLoading(true);
                try {
                  const res = await salesApi.tochkaImportAndApply({
                    date_from: tochkaDateFrom,
                    date_to: tochkaDateTo,
                  });
                  setTochkaImportResult(res);
                  setError('');
                } catch (err: any) {
                  setError(extractApiError(err, 'Ошибка импорта Точка Банк'));
                } finally {
                  setTochkaImportLoading(false);
                }
              }}
            >
              {tochkaImportLoading ? 'Загрузка...' : 'Загрузить выписку и зачислить'}
            </Button>
          </Box>
          {tochkaImportResult && (
            <Box sx={{ mt: 1 }}>
              <Typography variant="subtitle2">Результат:</Typography>
              <Typography variant="body2">Зачислено: {tochkaImportResult.applied.length}. Без совпадения (no match): {tochkaImportResult.no_match.length}. Несколько кандидатов (ambiguous): {tochkaImportResult.ambiguous.length}.</Typography>
              {tochkaImportResult.no_match.length > 0 && (
                <Typography variant="body2" color="warning.main" sx={{ mt: 0.5 }}>
                  Не найдена карточка с таким плательщиком: {tochkaImportResult.no_match.map((n) => `${n.payer_name} (${n.amount} ₽, ${n.date})`).join('; ')}. Проверьте ФИО родителя в карточке ученика или добавьте карточку.
                </Typography>
              )}
              {tochkaImportResult.ambiguous.length > 0 && (
                <Typography variant="body2" color="info.main" sx={{ mt: 0.5 }}>
                  Несколько учеников с одинаковым ФИО плательщика: {tochkaImportResult.ambiguous.map((a) => a.payer_name).join(', ')}. Зачислите вручную или уточните плательщика в выписке.
                </Typography>
              )}
            </Box>
          )}
        </Paper>

        <Paper sx={sectionPaperSx('integrations')}>
          <Typography variant="h6" mb={1}>MAX мессенджер — привязка личного аккаунта</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Сообщения из CRM могут уходить в MAX от вашего личного аккаунта (как от человека). Есть два варианта: <strong>GREEN-API (бесплатно)</strong> — тариф MAX Developer, до 3 чатов; или api-messenger.com (платно). Привязка по QR или в ЛК сервиса.
          </Typography>
          {!maxPersonalConfigured ? (
            <Alert severity="info">
              Личный аккаунт не настроен. <strong>Бесплатно:</strong> зарегистрируйтесь на{' '}
              <a href="https://console.green-api.com" target="_blank" rel="noopener noreferrer">console.green-api.com</a>, создайте инстанс MAX, отсканируйте QR в ЛК, затем в .env на сервере добавьте GREEN_API_BASE_URL, GREEN_API_ID_INSTANCE, GREEN_API_TOKEN (значения в ЛК). <strong>Платно:</strong> api-messenger.com — MAX_PERSONAL_TOKEN в .env, затем кнопка «Показать QR» ниже.
            </Alert>
          ) : maxPersonalProvider === 'greenapi' ? (
            <Alert severity="success" sx={{ py: 0.5 }}>
              Используется GREEN-API (бесплатный тариф). Привязка и QR — в{' '}
              <a href="https://console.green-api.com" target="_blank" rel="noopener noreferrer">личном кабинете GREEN-API</a>. На бесплатном тарифе — до 3 чатов, отправка сообщений без лимита.
            </Alert>
          ) : (
            <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 1 }}>
              <Typography variant="body2" color="text.secondary">api-messenger.com: получите QR ниже и отсканируйте в ЛК сервиса.</Typography>
              <Button
                variant="outlined"
                size="small"
                disabled={maxQrLoading}
                onClick={async () => {
                  setMaxQrImg(null);
                  setMaxQrLoading(true);
                  try {
                    const res = await maxApi.getPersonalQr();
                    setMaxQrImg(res.img);
                  } catch {
                    setError('Не удалось получить QR. Проверьте MAX_PERSONAL_TOKEN на сервере.');
                  } finally {
                    setMaxQrLoading(false);
                  }
                }}
              >
                {maxQrLoading ? 'Загрузка…' : 'Показать QR для привязки'}
              </Button>
              {maxQrImg && (
                <Box sx={{ textAlign: 'center', mt: 1 }}>
                  <Box
                    component="img"
                    src={`data:image/png;base64,${maxQrImg}`}
                    alt="QR для привязки MAX"
                    sx={{ maxWidth: 220, border: 1, borderColor: 'divider', borderRadius: 1 }}
                  />
                  <Typography variant="caption" display="block" color="text.secondary" sx={{ mt: 0.5 }}>
                    Отсканируйте в ЛК api-messenger.com
                  </Typography>
                </Box>
              )}
            </Box>
          )}
        </Paper>

        <Paper sx={sectionPaperSx('integrations')}>
          <Typography variant="h6" mb={1}>Google Контакты — синхронизация</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            Контакты из выбранной Google-группы приходят в /owner-workspace/contacts раз в 15 минут. Поток
            односторонний: Google → система, пустые поля с его стороны уже заполненные значения не затирают.
          </Typography>
          <GoogleContactsSyncPanel isFullAccess={true} />
        </Paper>

        <Paper sx={sectionPaperSx('leads')}>
          <Typography variant="h6" mb={1}>Источники лида</Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1 }}>
            <TextField
              size="small"
              label="Новый источник"
              value={newSource}
              onChange={(e) => setNewSource(e.target.value)}
            />
            <Button
              variant="contained"
              onClick={() => safeAction(async () => {
                if (!newSource.trim()) return;
                await salesApi.createLeadSource(newSource.trim());
                setNewSource('');
              })}
            >
              Добавить
            </Button>
          </Box>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название</TableCell>
                <TableCell>Активен</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {sources.map((s) => (
                <TableRow key={s.id}>
                  <TableCell>{s.name}</TableCell>
                  <TableCell>
                    <Switch
                      checked={s.is_active}
                      onChange={(e) => safeAction(() => salesApi.updateLeadSource(s.id, { is_active: e.target.checked }))}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('tasks')}>
          <Typography variant="h6" mb={1}>Список задач</Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1 }}>
            <TextField
              size="small"
              label="Новая задача"
              value={newTemplate}
              onChange={(e) => setNewTemplate(e.target.value)}
            />
            <Button
              variant="contained"
              onClick={() => safeAction(async () => {
                if (!newTemplate.trim()) return;
                await salesApi.createLeadTaskTemplate(newTemplate.trim());
                setNewTemplate('');
              })}
            >
              Добавить
            </Button>
          </Box>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название</TableCell>
                <TableCell>Активна</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {templates.map((t) => (
                <TableRow key={t.id}>
                  <TableCell>{t.name}</TableCell>
                  <TableCell>
                    <Switch
                      checked={t.is_active}
                      onChange={(e) => safeAction(() => salesApi.updateLeadTaskTemplate(t.id, { is_active: e.target.checked }))}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('tasks')}>
          <Typography variant="h6" mb={1}>Список статусов задач</Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1, alignItems: 'center', flexWrap: 'wrap' }}>
            <TextField
              size="small"
              label="Новый статус"
              value={newStatus}
              onChange={(e) => setNewStatus(e.target.value)}
            />
            <FormControlLabel
              control={<Switch checked={newStatusClosed} onChange={(e) => setNewStatusClosed(e.target.checked)} />}
              label="Закрывающий"
            />
            <Button
              variant="contained"
              onClick={() => safeAction(async () => {
                if (!newStatus.trim()) return;
                await salesApi.createLeadTaskStatus({ name: newStatus.trim(), is_closed: newStatusClosed });
                setNewStatus('');
                setNewStatusClosed(false);
              })}
            >
              Добавить
            </Button>
          </Box>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название</TableCell>
                <TableCell>Закрывающий</TableCell>
                <TableCell>Активен</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {statuses.map((st) => (
                <TableRow key={st.id}>
                  <TableCell>{st.name}</TableCell>
                  <TableCell>{st.is_closed ? 'Да' : 'Да'}</TableCell>
                  <TableCell>
                    <Switch
                      checked={st.is_active}
                      onChange={(e) => safeAction(() => salesApi.updateLeadTaskStatus(st.id, { is_active: e.target.checked }))}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('leads')}>
          <Typography variant="h6" mb={1}>Статусы лида </Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1, alignItems: 'center', flexWrap: 'wrap' }}>
            <TextField
              size="small"
              label="Новый статус лида"
              value={newLeadStatus}
              onChange={(e) => setNewLeadStatus(e.target.value)}
            />
            <FormControl size="small" sx={{ minWidth: 220 }}>
              <InputLabel id="new-lead-status-base-label">Базовая стадия</InputLabel>
              <Select
                labelId="new-lead-status-base-label"
                label="Базовая стадия"
                value={newLeadStatusBase}
                onChange={(e) => setNewLeadStatusBase(e.target.value as LeadStatus)}
              >
                {(Object.keys(leadStatusLabels) as LeadStatus[]).map((status) => (
                  <MenuItem key={status} value={status}>
                    {leadStatusLabels[status]}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <Button
              variant="contained"
              onClick={() => safeAction(async () => {
                if (!newLeadStatus.trim()) return;
                await salesApi.createLeadStatus({ name: newLeadStatus.trim(), base_status: newLeadStatusBase });
                setNewLeadStatus('');
                setNewLeadStatusBase('new');
              })}
            >
              Добавить
            </Button>
          </Box>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название</TableCell>
                <TableCell>Базовая стадия</TableCell>
                <TableCell>Активен</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {leadStatuses.map((st) => (
                <TableRow key={st.id}>
                  <TableCell>{st.name}</TableCell>
                  <TableCell>{leadStatusLabels[st.base_status]}</TableCell>
                  <TableCell>
                    <Switch
                      checked={st.is_active}
                      onChange={(e) => safeAction(() => salesApi.updateLeadStatus(st.id, { is_active: e.target.checked }))}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>

        <Paper sx={sectionPaperSx('templates')}>
          <Typography variant="h6" mb={1}>Шаблоны отправки инфо</Typography>
          <Box sx={{ display: 'flex', gap: 1, mb: 1, flexWrap: 'wrap' }}>
            <TextField
              size="small"
              label="Название шаблона"
              value={newInfoTemplateName}
              onChange={(e) => setNewInfoTemplateName(e.target.value)}
            />
            <TextField
              size="small"
              label="Текст шаблона"
              value={newInfoTemplateBody}
              onChange={(e) => setNewInfoTemplateBody(e.target.value)}
              sx={{ minWidth: 420 }}
            />
            <Button
              variant="contained"
              onClick={() => safeAction(async () => {
                if (!newInfoTemplateName.trim() || !newInfoTemplateBody.trim()) return;
                await salesApi.createLeadInfoTemplate({
                  name: newInfoTemplateName.trim(),
                  body: newInfoTemplateBody.trim(),
                });
                setNewInfoTemplateName('');
                setNewInfoTemplateBody('');
              })}
            >
              Добавить
            </Button>
          </Box>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Название</TableCell>
                <TableCell>Текст</TableCell>
                <TableCell>Активен</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {infoTemplates.map((tpl) => (
                <TableRow key={tpl.id}>
                  <TableCell>{tpl.name}</TableCell>
                  <TableCell>{tpl.body}</TableCell>
                  <TableCell>
                    <Switch
                      checked={tpl.is_active}
                      onChange={(e) => safeAction(() => salesApi.updateLeadInfoTemplate(tpl.id, { is_active: e.target.checked }))}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>

        {settingsTab === 'trainerRates' && canAccessTrainerRates && (
          <Paper sx={{ p: 2 }}>
            <Typography variant="h6" mb={1}>Ставки тренеров</Typography>
            <TrainerRatesSettingsSection />
          </Paper>
        )}

        {settingsTab === 'ownerWorkspace' && (
          <Paper sx={{ p: 2 }}>
            <Typography variant="h6" mb={1}>Настройки контрагентов и таск трекера</Typography>
            <OwnerWorkspaceSettingsSection />
          </Paper>
        )}

        {settingsTab === 'programMakeup' && (
          <Paper sx={{ p: 2 }}>
            <Typography variant="h6" mb={1}>Совместимость программ (отработки)</Typography>
            <ProgramMakeupContent />
          </Paper>
        )}

        {settingsTab === 'studentPortal' && (
          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" mb={2}>Кабинет ученика</Typography>
            <FormControlLabel
              control={
                <Switch
                  checked={portalSettings.show_abonement}
                  disabled={portalSettingsLoading}
                  onChange={async (e) => {
                    setPortalSettingsLoading(true);
                    try {
                      const updated = await studentPortalAdminApi.updatePortalSettings({ show_abonement: e.target.checked, useful_links: portalSettings.useful_links });
                      setPortalSettings(updated);
                    } catch (err: any) {
                      setError(extractApiError(err, 'Не удалось сохранить настройку'));
                    } finally {
                      setPortalSettingsLoading(false);
                    }
                  }}
                />
              }
              label={
                <Box>
                  <Typography variant="body1">Показывать абонемент</Typography>
                  <Typography variant="caption" color="text.secondary">
                    Если включено — студент видит название своего абонемента и дату начала обучения в личном кабинете
                  </Typography>
                </Box>
              }
            />
          </Paper>
        )}

        {settingsTab === 'notes' && (
          <Paper sx={{ p: 2 }}>
            <Typography variant="h6" mb={0.5}>Доступ к заметкам по ролям</Typography>
            <Typography variant="body2" color="text.secondary" mb={2}>
              Включите доступ к странице «Заметки» для нужных ролей. Владелец всегда имеет доступ.
            </Typography>
            <Stack spacing={1}>
              {[
                { key: 'owner', label: 'Владелец (Owner)' },
                { key: 'admin', label: 'Администратор (Admin)' },
                { key: 'trainer', label: 'Преподаватель (Trainer)' },
                { key: 'sales', label: 'Продажи (Sales)' },
                { key: 'parent', label: 'Родитель (Parent)' },
                { key: 'guest', label: 'Гость (Guest)' },
              ].map(({ key, label }) => (
                <FormControlLabel
                  key={key}
                  control={
                    <Switch
                      checked={notesEnabledRoles.includes(key)}
                      disabled={key === 'owner' || notesSaving}
                      onChange={async (e) => {
                        const next = e.target.checked
                          ? [...notesEnabledRoles, key]
                          : notesEnabledRoles.filter((r) => r !== key);
                        setNotesSaving(true);
                        try {
                          const result = await settingsApi.setNotesEnabledRoles(next);
                          setNotesEnabledRoles(result.enabled_roles);
                        } catch (err: any) {
                          setError(extractApiError(err, 'Не удалось сохранить'));
                        } finally {
                          setNotesSaving(false);
                        }
                      }}
                    />
                  }
                  label={
                    <Stack direction="row" alignItems="center" spacing={1}>
                      <Typography variant="body2">{label}</Typography>
                      {key === 'owner' && (
                        <Typography variant="caption" color="text.disabled">(всегда включён)</Typography>
                      )}
                    </Stack>
                  }
                />
              ))}
            </Stack>
          </Paper>
        )}
      </Stack>

      {/* Edit school dialog */}
      <Dialog open={!!editingSchool} onClose={() => !editSchoolSaving && !contactSaving && setEditingSchool(null)} maxWidth="md" fullWidth>
        <DialogTitle>Редактировать школу</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            {editSchoolError && <Alert severity="error">{editSchoolError}</Alert>}
            <TextField size="small" label="Название" fullWidth required
              value={editSchoolDraft?.name ?? ''} disabled={editSchoolSaving}
              onChange={(e) => setEditSchoolDraft((d) => d ? { ...d, name: e.target.value } : d)} />
            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
              <TextField size="small" label="Город" fullWidth
                value={editSchoolDraft?.city ?? ''} disabled={editSchoolSaving}
                onChange={(e) => setEditSchoolDraft((d) => d ? { ...d, city: e.target.value } : d)} />
              <TextField size="small" label="Район" fullWidth
                value={editSchoolDraft?.district ?? ''} disabled={editSchoolSaving}
                onChange={(e) => setEditSchoolDraft((d) => d ? { ...d, district: e.target.value } : d)} />
            </Stack>
            <TextField size="small" label="Директор/ИО" fullWidth
              value={editSchoolDraft?.director ?? ''} disabled={editSchoolSaving}
              onChange={(e) => setEditSchoolDraft((d) => d ? { ...d, director: e.target.value } : d)} />
            <TextField size="small" label="Почта" type="email" fullWidth
              value={editSchoolDraft?.email ?? ''} disabled={editSchoolSaving}
              onChange={(e) => setEditSchoolDraft((d) => d ? { ...d, email: e.target.value } : d)} />
            <TextField size="small" label="Адрес" fullWidth
              value={editSchoolDraft?.address ?? ''} disabled={editSchoolSaving}
              onChange={(e) => setEditSchoolDraft((d) => d ? { ...d, address: e.target.value } : d)} />
            <TextField size="small" label="Телефон" fullWidth
              value={editSchoolDraft?.phone ?? ''} disabled={editSchoolSaving}
              onChange={(e) => setEditSchoolDraft((d) => d ? { ...d, phone: e.target.value } : d)} />
            <TextField size="small" label="Сайт" fullWidth
              value={editSchoolDraft?.website ?? ''} disabled={editSchoolSaving}
              onChange={(e) => setEditSchoolDraft((d) => d ? { ...d, website: e.target.value } : d)} />
            <FormControlLabel
              control={<Switch checked={editSchoolDraft?.is_active ?? true} disabled={editSchoolSaving}
                onChange={(e) => setEditSchoolDraft((d) => d ? { ...d, is_active: e.target.checked } : d)} />}
              label="Активна" />

            <Divider />

            {/* Contacts section */}
            <Stack direction="row" justifyContent="space-between" alignItems="center">
              <Typography variant="subtitle2">Дополнительные контакты</Typography>
              {!contactForm && (
                <Button size="small" startIcon={<AddIcon />} onClick={openAddContact}>
                  Добавить контакт
                </Button>
              )}
            </Stack>

            {schoolContactsLoading && <CircularProgress size={20} />}

            {contactError && <Alert severity="error" onClose={() => setContactError('')}>{contactError}</Alert>}

            {/* Contact form (add or edit) */}
            {contactForm && (
              <Paper variant="outlined" sx={{ p: 2 }}>
                <Typography variant="caption" color="text.secondary" sx={{ mb: 1, display: 'block' }}>
                  {editingContact ? 'Редактировать контакт' : 'Новый контакт'}
                </Typography>
                <Stack spacing={1.5}>
                  {editingContact ? (
                    <TextField size="small" label="ФИО *" fullWidth value={contactForm.full_name}
                      onChange={(e) => setContactForm(f => f ? { ...f, full_name: e.target.value } : f)}
                      disabled={contactSaving} />
                  ) : (
                    <Autocomplete
                      freeSolo
                      fullWidth
                      options={contactSuggestions}
                      loading={contactSuggestionsLoading}
                      value={null}
                      inputValue={contactInputValue}
                      getOptionLabel={(option) => typeof option === 'string' ? option : option.full_name}
                      filterOptions={(options) => options}
                      onInputChange={(_, value, reason) => {
                        if (reason === 'reset') return;
                        setContactInputValue(value);
                        setContactForm(f => f ? { ...f, full_name: value } : f);
                      }}
                      onChange={(_, value) => {
                        if (value && typeof value !== 'string') selectExistingContact(value);
                      }}
                      renderOption={(props, option) => (
                        <Box component="li" {...props} key={option.id} sx={{ display: 'block !important' }}>
                          <Typography variant="body2" fontWeight={600}>{option.full_name}</Typography>
                          <Typography variant="caption" color="text.secondary">
                            {[option.position, option.company, option.phone].filter(Boolean).join(' · ') || 'Контакт без дополнительных данных'}
                          </Typography>
                        </Box>
                      )}
                      renderInput={(params) => (
                        <TextField {...params} size="small" label="ФИО *" placeholder="Начните вводить ФИО из контактов…" disabled={contactSaving} />
                      )}
                    />
                  )}
                  <TextField size="small" label="Должность" fullWidth value={contactForm.position}
                    placeholder="Завуч, Учитель, Менеджер…"
                    onChange={(e) => setContactForm(f => f ? { ...f, position: e.target.value } : f)}
                    disabled={contactSaving} />
                  <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
                    <TextField size="small" label="Телефон" fullWidth value={contactForm.phone}
                      placeholder="+7(999) 123-45-67"
                      error={contactForm.phone.length > 0 && !isValidPhone(contactForm.phone)}
                      helperText={contactForm.phone.length > 0 && !isValidPhone(contactForm.phone) ? 'Введите 10 цифр номера' : ''}
                      onChange={(e) => setContactForm(f => f ? { ...f, phone: applyPhoneMask(e.target.value) } : f)}
                      onBlur={(e) => setContactForm(f => f ? { ...f, phone: applyPhoneMask(e.target.value) } : f)}
                      disabled={contactSaving} />
                    <TextField size="small" label="Доп. номер" fullWidth value={contactForm.phone_extra}
                      placeholder="+7(999) 123-45-67"
                      error={contactForm.phone_extra.length > 0 && !isValidPhone(contactForm.phone_extra)}
                      helperText={contactForm.phone_extra.length > 0 && !isValidPhone(contactForm.phone_extra) ? 'Введите 10 цифр номера' : ''}
                      onChange={(e) => setContactForm(f => f ? { ...f, phone_extra: applyPhoneMask(e.target.value) } : f)}
                      onBlur={(e) => setContactForm(f => f ? { ...f, phone_extra: applyPhoneMask(e.target.value) } : f)}
                      disabled={contactSaving} />
                  </Stack>
                  <TextField size="small" label="Почта" type="email" fullWidth value={contactForm.email}
                    onChange={(e) => setContactForm(f => f ? { ...f, email: e.target.value } : f)}
                    disabled={contactSaving} />
                  <TextField size="small" label="Заметка" fullWidth multiline rows={2} value={contactForm.note}
                    onChange={(e) => setContactForm(f => f ? { ...f, note: e.target.value } : f)}
                    disabled={contactSaving} />
                  <Stack direction="row" spacing={1} justifyContent="flex-end">
                    <Button size="small" onClick={cancelContactForm} disabled={contactSaving}>Отмена</Button>
                    <Button size="small" variant="contained" onClick={saveContact}
                      disabled={contactSaving || !contactForm.full_name.trim()}>
                      {contactSaving ? 'Сохраняем…' : 'Сохранить'}
                    </Button>
                  </Stack>
                </Stack>
              </Paper>
            )}

            {/* Contacts list */}
            {schoolContacts.length > 0 && (
              <Stack spacing={1}>
                {schoolContacts.map((c) => (
                  <Paper key={c.id} variant="outlined" sx={{ p: 1.5 }}>
                    <Stack direction="row" justifyContent="space-between" alignItems="flex-start">
                      <Box>
                        <Typography variant="body2" fontWeight={500}>{c.full_name}</Typography>
                        {c.position && (
                          <Typography variant="caption" color="text.secondary">{c.position}</Typography>
                        )}
                        <Stack direction="row" spacing={2} sx={{ mt: 0.5 }} flexWrap="wrap">
                          {c.phone && <Typography variant="caption">{c.phone}</Typography>}
                          {c.phone_extra && <Typography variant="caption">{c.phone_extra}</Typography>}
                          {c.email && <Typography variant="caption">{c.email}</Typography>}
                        </Stack>
                        {c.note && (
                          <Typography variant="caption" color="text.secondary" sx={{ mt: 0.5, display: 'block' }}>
                            {c.note}
                          </Typography>
                        )}
                      </Box>
                      <Stack direction="row" spacing={0.5}>
                        <Tooltip title="Редактировать">
                          <IconButton size="small" onClick={() => openEditContact(c)} disabled={!!contactForm}>
                            <EditIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title="Удалить">
                          <IconButton size="small" color="error" onClick={() => deleteContact(c)} disabled={!!contactForm || contactSaving}>
                            <DeleteIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      </Stack>
                    </Stack>
                  </Paper>
                ))}
              </Stack>
            )}

            {schoolContacts.length === 0 && !contactForm && !schoolContactsLoading && (
              <Typography variant="body2" color="text.secondary">
                Контакты не добавлены. Нажмите «Добавить контакт» чтобы указать ответственных учителей, завучей и т.д.
              </Typography>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEditingSchool(null)} disabled={editSchoolSaving || contactSaving}>Отмена</Button>
          <Button variant="contained" onClick={saveEditSchool} disabled={editSchoolSaving || !editSchoolDraft?.name.trim()}>
            {editSchoolSaving ? 'Сохраняем…' : 'Сохранить'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Template editor dialog */}
      <Dialog open={templateDialogOpen} onClose={() => setTemplateDialogOpen(false)} maxWidth="md" fullWidth>
        <DialogTitle>{editingTemplate ? 'Редактировать шаблон' : 'Новый шаблон'}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
              <TextField
                size="small"
                label="Название шаблона"
                value={templateName}
                onChange={(e) => setTemplateName(e.target.value)}
                sx={{ flex: 2 }}
              />
              {!editingTemplate && (
                <TextField
                  size="small"
                  label="Ключ (латиница, без пробелов)"
                  value={templateKey}
                  onChange={(e) => setTemplateKey(e.target.value.toLowerCase().replace(/\s+/g, '_'))}
                  helperText="Оставьте пустым для авто-генерации"
                  sx={{ flex: 1 }}
                />
              )}
            </Stack>

            {/* Articles editor */}
            <Box>
              <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
                <Typography variant="subtitle2">Статьи</Typography>
                <Button size="small" startIcon={<AddIcon />} onClick={() => openAddArticle(null)}>
                  Добавить статью
                </Button>
              </Stack>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Наименование</TableCell>
                    <TableCell>Код</TableCell>
                    <TableCell>Тип</TableCell>
                    <TableCell align="right">Действия</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {flattenArticleNodes(templateArticles).map(({ path, level, ...node }) => (
                    <TableRow key={path.join('-')}>
                      <TableCell sx={{ pl: 2 + level * 3 }}>{node.name}</TableCell>
                      <TableCell><Typography variant="body2" fontFamily="monospace">{node.code || '—'}</Typography></TableCell>
                      <TableCell>
                        <Chip
                          label={node.direction === 'income' ? 'Доход' : 'Расход'}
                          size="small"
                          color={node.direction === 'income' ? 'success' : 'error'}
                          variant="outlined"
                        />
                      </TableCell>
                      <TableCell align="right">
                        <Tooltip title="Добавить дочернюю статью">
                          <IconButton size="small" onClick={() => openAddArticle(path)}>
                            <AddIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                        <IconButton size="small" onClick={() => openEditArticle(path)}>
                          <EditIcon fontSize="small" />
                        </IconButton>
                        <IconButton
                          size="small"
                          color="error"
                          onClick={() => setTemplateArticles((prev) => deleteNodeAtPath(prev, path))}
                        >
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </TableCell>
                    </TableRow>
                  ))}
                  {templateArticles.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={4} align="center">
                        <Typography variant="body2" color="text.secondary">Статей нет</Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </Box>

            {/* Metrics editor */}
            <Box>
              <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1 }}>
                <Typography variant="subtitle2">Метрики</Typography>
                <Button size="small" startIcon={<AddIcon />} onClick={openAddMetric}>
                  Добавить метрику
                </Button>
              </Stack>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Наименование</TableCell>
                    <TableCell>Формула</TableCell>
                    <TableCell>Ед.</TableCell>
                    <TableCell align="right">Действия</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {templateMetrics.map((m, i) => (
                    <TableRow key={i}>
                      <TableCell>{m.name}</TableCell>
                      <TableCell><Typography variant="body2" fontFamily="monospace">{m.formula}</Typography></TableCell>
                      <TableCell>{m.unit || '—'}</TableCell>
                      <TableCell align="right">
                        <IconButton size="small" onClick={() => openEditMetric(i)}>
                          <EditIcon fontSize="small" />
                        </IconButton>
                        <IconButton
                          size="small"
                          color="error"
                          onClick={() => setTemplateMetrics((prev) => prev.filter((_, idx) => idx !== i))}
                        >
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </TableCell>
                    </TableRow>
                  ))}
                  {templateMetrics.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={4} align="center">
                        <Typography variant="body2" color="text.secondary">Метрик нет</Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </Box>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setTemplateDialogOpen(false)}>Отмена</Button>
          <Button variant="contained" onClick={saveTemplate} disabled={!templateName.trim()}>
            Сохранить
          </Button>
        </DialogActions>
      </Dialog>

      {/* Article node dialog */}
      <Dialog open={articleDialogOpen} onClose={() => setArticleDialogOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>{editingArticlePath ? 'Редактировать статью' : 'Новая статья'}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <TextField
              size="small"
              label="Наименование"
              value={articleName}
              onChange={(e) => {
                setArticleName(e.target.value);
                if (!articleCodeUserEdited.current) {
                  setArticleCode(transliterate(e.target.value));
                }
              }}
              fullWidth
              autoFocus
            />
            <TextField
              size="small"
              label="Код (латиница)"
              value={articleCode}
              onChange={(e) => {
                articleCodeUserEdited.current = true;
                setArticleCode(e.target.value);
              }}
              helperText="Заполняется автоматически из наименования"
              fullWidth
            />
            <FormControl size="small" fullWidth>
              <InputLabel>Тип</InputLabel>
              <Select
                label="Тип"
                value={articleDirection}
                onChange={(e) => setArticleDirection(e.target.value as 'income' | 'expense')}
              >
                <MenuItem value="income">Доход</MenuItem>
                <MenuItem value="expense">Расход</MenuItem>
              </Select>
            </FormControl>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setArticleDialogOpen(false)}>Отмена</Button>
          <Button variant="contained" onClick={saveArticleNode} disabled={!articleName.trim()}>
            {editingArticlePath ? 'Сохранить' : 'Добавить'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Metric dialog */}
      <Dialog open={metricDialogOpen} onClose={() => setMetricDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>{editingMetricIndex !== null ? 'Редактировать метрику' : 'Новая метрика'}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <TextField
              size="small"
              label="Наименование"
              value={metricName}
              onChange={(e) => setMetricName(e.target.value)}
              fullWidth
              placeholder="например: Налог УСН 6%, Маржа, НДС"
            />

            {/* Preset formula templates */}
            <Box>
              <Typography variant="caption" color="text.secondary" sx={{ mb: 0.5, display: 'block' }}>
                Готовые шаблоны (нажмите для вставки):
              </Typography>
              <Stack direction="row" flexWrap="wrap" gap={0.5}>
                {[
                  { label: 'УСН 6%', formula: 'SUM(revenue) * 0.06' },
                  { label: 'УСН 15%', formula: '(SUM(revenue) - SUM(costs)) * 0.15' },
                  { label: 'НДС 20%', formula: 'SUM(revenue_with_vat) * 0.2 / 1.2' },
                  { label: 'Прибыль', formula: 'SUM(revenue) - SUM(costs)' },
                  { label: 'Маржа %', formula: '(SUM(revenue) - SUM(costs)) / SUM(revenue) * 100' },
                  { label: 'ИП налог 6%', formula: 'SUM(revenue) * 0.06' },
                  { label: 'Средний чек', formula: 'SUM(revenue) / COUNT(revenue)' },
                ].map((tpl) => (
                  <Chip
                    key={tpl.label}
                    label={tpl.label}
                    size="small"
                    variant="outlined"
                    color="primary"
                    onClick={() => setMetricFormula(tpl.formula)}
                    sx={{ cursor: 'pointer' }}
                  />
                ))}
              </Stack>
            </Box>

            {/* Available article codes from the template */}
            {flattenArticleNodes(templateArticles).filter((n) => n.code).length > 0 && (
              <Box>
                <Typography variant="caption" color="text.secondary" sx={{ mb: 0.5, display: 'block' }}>
                  Коды статей шаблона (нажмите чтобы добавить SUM в формулу):
                </Typography>
                <Stack direction="row" flexWrap="wrap" gap={0.5}>
                  {flattenArticleNodes(templateArticles)
                    .filter((n) => n.code)
                    .map(({ path, level, code, name, direction }) => (
                      <Chip
                        key={path.join('-')}
                        label={`${code}`}
                        title={name}
                        size="small"
                        color={direction === 'income' ? 'success' : 'error'}
                        variant="outlined"
                        onClick={() =>
                          setMetricFormula((f) => (f.trim() ? `${f} + SUM(${code})` : `SUM(${code})`))
                        }
                        sx={{ cursor: 'pointer', fontFamily: 'monospace' }}
                      />
                    ))}
                </Stack>
              </Box>
            )}

            <TextField
              size="small"
              label="Формула"
              value={metricFormula}
              onChange={(e) => setMetricFormula(e.target.value)}
              fullWidth
              multiline
              minRows={2}
              placeholder="Например: SUM(revenue) * 0.06"
              helperText="Функции: SUM(код) — сумма транзакций, COUNT(код) — количество, AVG_TRANSACTION(код) — средний чек, BALANCE() — остаток на счетах. Поддерживается: +  −  *  /  ()"
            />
            <TextField
              size="small"
              label="Единица измерения"
              value={metricUnit}
              onChange={(e) => setMetricUnit(e.target.value)}
              fullWidth
              placeholder="₽, %, шт."
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setMetricDialogOpen(false)}>Отмена</Button>
          <Button variant="contained" onClick={saveMetricItem} disabled={!metricName.trim() || !metricFormula.trim()}>
            {editingMetricIndex !== null ? 'Сохранить' : 'Добавить'}
          </Button>
        </DialogActions>
      </Dialog>

    </Layout>
  );
};

export default SalesSettingsPage;
