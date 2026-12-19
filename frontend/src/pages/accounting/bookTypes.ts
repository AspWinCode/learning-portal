export type BookLine = {
  debit: string;
  credit: string;
  analytic: string;
  tax: string;
  patent: string;
  quantity: string | null;
  unit: string;
};
export type Voucher = {
  id: number;
  kind: string;
  day: string;
  number: string;
  memo: string;
  party: string;
  project: string;
  lines: (BookLine & { cents: number })[];
  source_id: number | null;
  reverses_id: number | null;
  file: string | null;
  author: number;
  created_at: string;
};
export type Feed = {
  rules?: { match: string[]; limit: number; revision: number; sample: number }[];
  mask: string;
  checked: string | null;
  through: string | null;
  error: string | null;
  ready: boolean;
  revision: number;
  counts: Record<string, number>;
  amounts: Record<string, number>;
  pending: number;
  estimates: Record<string, number>;
  projected_income: number;
  include_linked: boolean;
  manual: boolean;
};
export type BankItem = {
  category?: string;
  label?: string;
  reason?: string;
  reference?: string;
  id: number;
  day: string;
  party: string;
  cents: number;
  description: string;
  direction: string;
  duplicate: number | null;
  issue: 'new' | 'changed' | 'missing';
  voucher?: number;
  account: number | string;
};
export type Values = (string | number | null)[][];
export type Calculation = {
  id: number;
  month: number;
  ref: string;
  inputs: Record<string, string | number | boolean>;
  results: Record<string, string>;
};
export type Book = {
  drafts: {
    title: string;
    id: number;
    period: string;
    blocks: string[];
    values: Record<string, number>;
    check: string;
  }[];
  feed?: Feed | null;
  calculations: Calculation[];
  accounts: Record<string, string>;
  tax_codes: Record<string, string>;
  roles: Record<string, string>;
  version: number;
  closed: number;
  active: number[];
  documents: Voucher[];
  issues: BankItem[];
  trial: Values;
  detail: Values;
  funds: Values;
  tax: Values;
  tax_summary: Values;
  journal: Values;
  cash: number;
  result: number;
  unbalanced: number;
};
export type Editor = { kind: 'opening' | 'entry' | 'exclude'; source?: BankItem };
export type Action = {
  kind: 'close' | 'reverse' | 'carry';
  target: number;
  title: string;
  description: string;
};
export const presets = [
  ['Ручная проводка', '', ''],
  ['Поступила оплата от клиента', '51', '62'],
  ['Оказаны услуги', '62', '90.01'],
  ['Получен аванс покупателя', '51', '62.02'],
  ['Оплата поставщику', '60', '51'],
  ['Услуги поставщика', '26', '60'],
  ['Материалы от поставщика', '10', '60'],
  ['Списание материалов', '20', '10'],
  ['Себестоимость услуг', '90.02', '20'],
  ['Начислена зарплата', '26', '70'],
  ['Удержан НДФЛ', '70', '68.01'],
  ['Выплачена зарплата', '70', '51'],
  ['Начислены взносы', '26', '69'],
  ['Перечислен ЕНП', '68.90', '51'],
  ['Входной НДС', '19', '60'],
  ['Начислен НДС с продажи', '90.03', '68.02'],
  ['Приобретено основное средство', '08', '60'],
  ['Ввод в эксплуатацию', '01', '08'],
  ['Начислена амортизация', '26', '02'],
  ['Комиссия банка', '91.02', '51'],
  ['Начислено целевое финансирование', '76', '86'],
  ['Получены целевые средства по расчётам', '51', '76'],
  ['Списание расходов за счёт программы', '86', '20'],
  ['Ввод дебетового остатка', '', '00'],
  ['Ввод кредитового остатка', '00', ''],
];
export const months = [
  'Январь',
  'Февраль',
  'Март',
  'Апрель',
  'Май',
  'Июнь',
  'Июль',
  'Август',
  'Сентябрь',
  'Октябрь',
  'Ноябрь',
  'Декабрь',
];
