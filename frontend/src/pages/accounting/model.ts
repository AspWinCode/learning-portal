import { api } from '../../services/api/client';

export type Patent = {
  number: string;
  start: string;
  end: string;
  cost: number | null;
  first_due: string | null;
};
export type Profile = {
  id?: number;
  name: string;
  inn: string;
  entity: string;
  year: number;
  start: string;
  region: string;
  regime: string;
  feed?: import('./bookTypes').Feed | null;
  ogrn?: string;
  kpp?: string;
  okpo?: string;
  okved?: string;
  legal_name?: string;
  notes?: string;
  plan?: string;
  plan_date?: string | null;
  plan_sent?: boolean;
  confirmed_regime?: boolean;
  planned_patent?: boolean;
  employees: string;
  contracts: string;
  vat: string;
  funds: string;
  patents: Patent[];
  accounts: number[];
  certificate: string | null;
  responsible: string;
  revision: number;
  last_check?: string | null;
};
export type Receipt = {
  id: number;
  state: string;
  note: string;
  created_at: string;
  file_type: string | null;
};
export type Task = {
  code?: string;
  enp?: string;
  bank_phase?: string;
  bank_label?: string;
  bank_checked?: number;
  bank_error?: string;
  id: number;
  profile_id: number;
  title: string;
  kind: string;
  channel: string;
  due: string;
  reason: string;
  state: string;
  revision: number;
  amount: number | null;
  events: Receipt[];
};
export type Dashboard = {
  ens?: Record<string, import('./Ens').Snapshot>;
  pilot?: Record<
    number,
    { treasury?: { day: string; cents: number }[]; approved: boolean; periods?: number[][]; injury?: number }
  >;
  today: string;
  profiles: Profile[];
  tasks: Task[];
};
export type Account = { id: number; name: string; owner_scope: string };
export type Turnover = { account_id: number; direction: string; amount: number; count: number };

export const entities: Record<string, string> = { ip: 'ИП', ooo: 'ООО', ano: 'АНО' };
export const regimes: Record<string, string> = {
  unknown: 'Уточнить',
  usn: 'УСН · доходы',
  ausn: 'АУСН · доходы 8%',
  net: 'УСН · доходы минус расходы',
  osno: 'ОСНО',
  psn: 'ПСН',
  other: 'Другой режим',
};
export const kinds: Record<string, string> = {
  review: 'Проверка',
  report: 'Отчёт',
  payment: 'Платёж',
  request: 'Требование',
};
export const states: Record<string, string> = {
  open: 'К выполнению',
  prepared: 'Подготовлено',
  sent: 'Ждём ответ',
  rejected: 'Отказ',
  confirmed: 'Подтверждено вручную',
  excluded: 'Не применяется',
};
export const isDone = (t: Task) => ['confirmed', 'excluded'].includes(t.state);
export const label = (p: Profile) => entities[p.entity] + ' · ' + p.name + ' · ' + p.year;
export const dateLabel = (d: string) =>
  new Date(d + 'T12:00:00').toLocaleDateString('ru-RU', { day: 'numeric', month: 'short', year: 'numeric' });
export const offset = (d: string, days: number) =>
  new Date(Date.parse(d) + 86400000 * days).toISOString().slice(0, 10);
export const money = (v: number) => v.toLocaleString('ru-RU', { style: 'currency', currency: 'RUB' });
export function errorText(error: any) {
  const d = error?.response?.data?.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) return d.map((e) => e.msg.replace('Value error, ', '')).join('. ');
  return 'Не удалось получить подтверждение от сервера. Обновите страницу перед повтором.';
}
export function emptyProfile(today: string): Profile {
  return {
    name: '',
    inn: '',
    entity: 'ip',
    year: Number(today.slice(0, 4)),
    start: today,
    region: 'Иркутская область',
    regime: 'unknown',
    employees: 'unknown',
    contracts: 'unknown',
    vat: 'unknown',
    funds: 'unknown',
    patents: [],
    accounts: [],
    certificate: null,
    responsible: '',
    revision: 0,
  };
}

type Guide = { title: string; url: string; action: string; steps: string[]; proof: string; source?: string };
const fns = 'https://service.nalog.ru/nbo/';
const ip = 'https://lkip2.nalog.ru/';
const receipt =
  'Сохраните копию формы и итоговую квитанцию о приёме. При отказе укажите причину и исправьте документ.';
const signed =
  'Проверьте ИНН, период и номер корректировки. Подпишите в кабинете и сохраните идентификатор отправки.';
const pack =
  'Подготовьте форму в бесплатной программе «Налогоплательщик ЮЛ». Проверьте контрольные соотношения и сформируйте транспортный контейнер по инструкции ФНС.';
export const guides: Record<string, Guide> = {
  fns: {
    title: 'ФНС',
    url: fns,
    action: 'Открыть сервис ФНС',
    steps: [
      'Проверьте доступность формы за нужный период, срок КЭП, полномочия и идентификатор абонента. Декларация НДС здесь недоступна.',
      pack,
      'Загрузите контейнер, проверьте реквизиты, отправьте и проверьте результат обработки.',
    ],
    proof: receipt,
    source: 'https://www.nalog.gov.ru/rn25/ifns/r25_03/info/16632831/',
  },
  usn: {
    title: 'УСН · ЛК ИП',
    url: ip,
    action: 'Открыть ЛК ИП',
    steps: [
      'Сверьте режим, ставку, поквартальные доходы, возвраты, допустимые расходы, уменьшения и авансы. При совмещении отделите патент.',
      'Войдите с КЭП. Выберите «Жизненные ситуации» → «НБО» → «Направить документ» → «Заполнить декларацию по УСН онлайн».',
      'Сопоставьте итог с регистрами. ' + signed,
    ],
    proof: receipt,
    source: 'https://www.nalog.gov.ru/rn92/news/activities_fts/16616046/',
  },
  ens: {
    title: 'Расчёты с бюджетом',
    url: ip,
    action: 'Открыть ЛК ИП',
    steps: [
      'Сверьте начисление по документу, уменьшения, авансы и ранее внесённые платежи.',
      'Откройте ЕНС плательщика. Уточните сальдо и предстоящие списания. При расхождении запросите сверку до повторной уплаты.',
      'Если требуется, пополните ЕНС установленным способом. После срока проверьте распределение средств.',
    ],
    proof:
      'Укажите реквизиты подтверждения исполнения. Списание со счёта само по себе не подтверждает распределение на ЕНС.',
    source: 'https://www.nalog.gov.ru/rn77/ip/in_premip/',
  },
  patent: {
    title: 'Патент ИП',
    url: ip,
    action: 'Открыть ЛК ИП',
    steps: [
      'Сверьте выданный патент, территорию, вид деятельности, срок, стоимость и график в документе.',
      'Для патента до 31 декабря проверьте платёж к 28 декабря с учётом переносов. Учтите первый платёж и подтверждённые уменьшения.',
      'Проверьте обязательства на ЕНС. Если требуется, пополните счёт и сверьте исполнение.',
    ],
    proof: 'Укажите реквизиты сверки с ФНС по конкретному патенту.',
    source: 'https://www.nalog.gov.ru/rn77/taxation/taxes/patent/',
  },
  books: {
    title: 'ГИР БО',
    url: fns,
    action: 'Открыть сервис ФНС',
    steps: [
      'Проверьте применимость исключений, состав годовой отчётности и необходимость аудита. Закройте период по регистрам и сверьте баланс.',
      pack,
      'Проверьте поддержку формы, сертификат и идентификатор абонента. Загрузите контейнер и получите ответ.',
    ],
    proof: receipt,
    source: 'https://www.nalog.gov.ru/rn77/news/activities_fts/16609341/',
  },
  nko: {
    title: 'Минюст · НКО',
    url: 'https://nco.minjust.gov.ru/',
    action: 'Открыть портал НКО',
    steps: [
      'Войдите через учётную запись с доступом к организации. Проверьте ИНН и полномочия.',
      'Выберите годовую отчётность за нужный период. Для отчётов с 2025 года используйте единую форму по приказу № 336.',
      'Сверьте программы, источники и расходование средств с регистрами. Заполните применимые разделы и подтвердите отправку.',
    ],
    proof: 'Сохраните итоговый ответ портала. Отчёты грантодателям контролируйте отдельно.',
    source: 'https://minjust.gov.ru/ru/pages/otchetnost-nekommercheskih/',
  },
  sfr: {
    title: 'СФР · ЕФС-1',
    url: 'https://lk-new.sfr.gov.ru/',
    action: 'Открыть кабинет страхователя',
    steps: [
      'Определите подраздел и срок по документу. При приёме или увольнении проверяйте срок сразу, не ждите ежемесячной сверки.',
      'Выберите страхователя в ЕЦП и раздел ЕФС-1. Проверьте поддержку нужного подраздела, полномочия и средства подписи.',
      'Заполните или загрузите сведения. Сверьте данные сотрудника, даты и реквизиты документа. Подпишите и отправьте.',
    ],
    proof: 'Проверьте протокол по каждому сотруднику. Частичное принятие требует разбора.',
    source: 'https://sfr.gov.ru/employers/lk_insurer/baza_znanij/efs_1/',
  },
  stat: {
    title: 'Росстат',
    url: 'https://websbor.rosstat.gov.ru/online/info',
    action: 'Проверить перечень',
    steps: [
      'Введите ИНН, ОГРН или ОКПО нужного плательщика. Сохраните перечень с датой проверки.',
      'Если формы назначены, добавьте отдельные задачи с периодами и сроками. Проверьте указания для отсутствующих показателей.',
      'В кабинете респондента выберите форму, заполните или загрузите файл, выполните проверки, подпишите и отправьте.',
    ],
    proof: 'Для проверки сохраните перечень, для сдачи — итоговый протокол.',
    source: 'https://rosstat.gov.ru/respondents',
  },
  vat: {
    title: 'НДС',
    url: 'https://www.nalog.gov.ru/rn25/ifns/r25_03/info/16632831/',
    action: 'Проверить ограничения ФНС',
    steps: [
      'Проверьте режим, статус налогового агента, лимиты и освобождения за конкретный период.',
      'Бесплатный сервис НБО эту декларацию не принимает. Если обязателен оператор по ТКС, универсальный бесплатный маршрут не подтверждён.',
      'Заранее уточните допустимый способ в ИФНС. Обычное обращение не заменяет сдачу. Установите отдельные сроки уплаты.',
    ],
    proof: receipt,
  },
  osno: {
    title: 'ИП · 3-НДФЛ',
    url: 'https://lkfl2.nalog.ru/lkfl/',
    action: 'Открыть кабинет ФНС',
    steps: [
      'Сверьте доходы, вычеты, авансы и ставки за период по налоговым регистрам.',
      'Проверьте доступность формы 3-НДФЛ за выбранный год для предпринимательских доходов. Заполните нужные разделы.',
      signed,
    ],
    proof: receipt,
    source: 'https://www.nalog.gov.ru/rn77/taxation/taxes/ndfl/ndfl_ip/',
  },
  internal: {
    title: 'Внутренняя проверка',
    url: '',
    action: '',
    steps: [
      'Сверьте первичные документы, регистры и входящие требования ведомств.',
      'Зафиксируйте расхождения и внесите отдельные задачи с фактическими сроками.',
    ],
    proof: 'Укажите дату, результат сверки и реквизиты документа.',
  },
};
export function guideFor(task: Task, p: Profile): Guide {
  const key = task.channel;
  if (p.regime === 'ausn' && key === 'fns')
    return {
      ...guides.fns,
      title: 'АвтоУСН · сверка с ФНС',
      url: 'https://lkul.nalog.ru/',
      action: 'Кабинет ООО',
      source: 'https://ausn.nalog.gov.ru/',
      steps: [
        'Сверьте разметку операций уполномоченного банка, ККТ и ручные записи.',
        'Сопоставьте налог с уведомлением ФНС и проверьте ЕНС.',
        'Зафиксируйте результат в LMS.',
      ],
    };
  if (key === 'usn' && p.entity !== 'ip')
    return { ...guides.fns, source: 'https://www.nalog.gov.ru/rn77/taxation/taxes/usn/' };
  if (key === 'ens' && p.entity !== 'ip')
    return {
      ...guides.ens,
      url: 'https://lkul.nalog.ru/',
      action: 'Открыть ЛК организации',
      source: undefined,
    };
  if (key === 'stat' && task.kind === 'report')
    return { ...guides.stat, url: 'https://websbor.rosstat.gov.ru/online/', action: 'Кабинет респондента' };
  return guides[key] || guides.internal;
}
export function download(blob: Blob, name: string) {
  const href = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = href;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(href), 30000);
}
export async function fetchFile(e: Receipt) {
  const { data } = await api.get('/accounting/files/' + e.id, { responseType: 'blob' });
  download(data, 'receipt-' + e.id + '.' + e.file_type);
}
export function exportCalendar(tasks: Task[]) {
  const stamp = new Date().toISOString().replace(/[-:]/g, '').split('.')[0] + 'Z';
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//TirSkix//Accounting//RU'];
  for (const t of tasks) {
    lines.push(
      'BEGIN:VEVENT',
      'UID:acc-' + t.id + '@tirskix.space',
      'DTSTAMP:' + stamp,
      'SEQUENCE:' + t.revision,
      'DTSTART;VALUE=DATE:' + t.due.replace(/-/g, ''),
      'DTEND;VALUE=DATE:' + offset(t.due, 1).replace(/-/g, ''),
      'SUMMARY:Бухгалтерия · ' + kinds[t.kind] + ' №' + t.id,
      'URL:https://tirskix.space/owner/tax-calendar',
      'BEGIN:VALARM',
      'TRIGGER:-P1D',
      'ACTION:DISPLAY',
      'DESCRIPTION:Проверить срок в LMS',
      'END:VALARM',
      'END:VEVENT',
    );
  }
  lines.push('END:VCALENDAR', '');
  download(new Blob([lines.join('\r\n')], { type: 'text/calendar' }), 'lms-accounting.ics');
}
