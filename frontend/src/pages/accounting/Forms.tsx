import React, { useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControlLabel,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import { api } from '../../services/api/client';
import {
  Account,
  Dashboard,
  Profile,
  Task,
  dateLabel,
  entities,
  errorText,
  fetchFile,
  guideFor,
  guides,
  kinds,
  label,
  regimes,
  states,
  emptyProfile,
} from './model';

import { Enp } from './Enp';
import { Packages } from './Packages';

const grid = { display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 2 };
const options = (values: Record<string, string>) =>
  Object.entries(values).map(([v, n]) => (
    <MenuItem key={v} value={v}>
      {n}
    </MenuItem>
  ));
const answers = { unknown: 'Уточнить', yes: 'Да', no: 'Нет' };
type Common = { close: () => void; saved: (id?: number) => Promise<void> };
function Form({
  title,
  children,
  close,
  submit,
  button = 'Сохранить',
}: {
  title: string;
  children: React.ReactNode;
  close: () => void;
  submit: () => Promise<void>;
  button?: string;
}) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  return (
    <Dialog open fullWidth maxWidth="sm" onClose={() => !loading && close()} scroll="paper">
      <DialogTitle>{title}</DialogTitle>
      <DialogContent dividers>
        <Stack
          id="accounting-form"
          component="form"
          spacing={2}
          sx={{ pt: 1 }}
          onSubmit={async (e) => {
            e.preventDefault();
            if (loading) return;
            setLoading(true);
            setError('');
            try {
              await submit();
            } catch (err) {
              setError(errorText(err));
            } finally {
              setLoading(false);
            }
          }}
        >
          {children}
        </Stack>
      </DialogContent>
      {error && <Alert severity="error">{error}</Alert>}
      <DialogActions>
        <Button disabled={loading} onClick={close}>
          Отмена
        </Button>
        <Button disabled={loading} form="accounting-form" type="submit" variant="contained">
          {loading ? 'Сохраняем…' : button}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
export function ProfileForm({
  initial,
  accounts,
  close,
  saved,
}: { initial: Profile; accounts: Account[] } & Common) {
  const [p, set] = useState(initial);
  const patch = (fields: Partial<Profile>) => set((prev) => ({ ...prev, ...fields }));
  const ip = p.entity === 'ip';
  const dateProps = { type: 'date', InputLabelProps: { shrink: true } };
  const question = (field: 'employees' | 'contracts' | 'vat' | 'funds', title: string) => (
    <TextField select label={title} value={p[field]} onChange={(e) => patch({ [field]: e.target.value })}>
      {options(answers)}
    </TextField>
  );
  return (
    <Form
      title={p.id ? 'Настройки плательщика' : 'Новый плательщик'}
      close={close}
      submit={async () => {
        const { id, last_check, feed, ...body } = p;
        const r = await api.post('/accounting/profiles', body, { params: { profile_id: id } });
        await saved(r.data.id);
      }}
    >
      <Box sx={grid}>
        <TextField
          select
          disabled={!!p.id}
          label="Форма"
          value={p.entity}
          onChange={(e) =>
            patch({
              entity: e.target.value,
              patents: [],
              regime: 'unknown',
              plan: '',
              plan_date: null,
              planned_patent: false,
              confirmed_regime: false,
              funds: 'unknown',
            })
          }
        >
          {options(entities)}
        </TextField>
        <TextField
          label="Название для себя"
          required
          inputProps={{ maxLength: 90 }}
          value={p.name}
          onChange={(e) => patch({ name: e.target.value })}
        />
        <TextField
          disabled={!!p.id}
          label="ИНН"
          inputProps={{
            inputMode: 'numeric',
            pattern: ip ? '[0-9]{12}' : '[0-9]{10}',
            maxLength: ip ? 12 : 10,
          }}
          helperText={ip ? '12 цифр' : '10 цифр'}
          required
          value={p.inn}
          onChange={(e) => patch({ inn: e.target.value.trim() })}
        />
        <TextField label="Регион" value={p.region} onChange={(e) => patch({ region: e.target.value })} />
        <TextField
          disabled={!!p.id}
          select
          label="Отчётный год"
          value={p.year}
          onChange={(e) => patch({ year: +e.target.value, start: e.target.value + '-01-01', patents: [] })}
        >
          {[2025, 2026, 2027].map((y) => (
            <MenuItem key={y} value={y}>
              {y}
            </MenuItem>
          ))}
        </TextField>
        <TextField
          {...dateProps}
          disabled={!!p.id}
          required
          label="Начать контроль с"
          value={p.start}
          onChange={(e) => patch({ start: e.target.value })}
          inputProps={{ min: p.year + '-01-01', max: p.year + '-12-31' }}
        />
      </Box>
      <Typography variant="body2" color="text.secondary">
        Сроки до начала контроля не создаются. Прошлые периоды и незакрытые обязательства нужно сверить
        отдельно. На каждый год создаётся свой профиль.
      </Typography>
      <TextField
        select
        label="Основной налоговый режим"
        value={p.regime}
        onChange={(e) => patch({ regime: e.target.value })}
      >
        {options(
          Object.fromEntries(
            Object.entries(regimes).filter(
              ([k]) => (ip || k !== 'psn') && (k !== 'ausn' || p.entity === 'ooo'),
            ),
          ),
        )}
      </TextField>
      <Box sx={grid}>
        {question('employees', 'Наёмные работники')}
        <FormControlLabel
          control={
            <Checkbox
              checked={!!p.confirmed_regime}
              onChange={(e) => patch({ confirmed_regime: e.target.checked })}
            />
          }
          label="Режим подтверждён владельцем"
        />
        {question('contracts', 'Выплаты по ГПХ')}
        {question('vat', 'Обязанность по НДС')}
        {p.entity === 'ano' && question('funds', 'Целевые поступления')}
        <TextField
          {...dateProps}
          label="КЭП действует до"
          value={p.certificate || ''}
          onChange={(e) => patch({ certificate: e.target.value || null })}
        />
        <TextField
          label="Ответственный"
          placeholder="Владелец"
          value={p.responsible}
          onChange={(e) => patch({ responsible: e.target.value })}
        />
      </Box>
      <Typography fontWeight={700}>Реквизиты и переходы</Typography>
      <TextField
        label="Полное наименование"
        value={p.legal_name || ''}
        onChange={(e) => patch({ legal_name: e.target.value })}
      />
      <Box sx={grid}>
        <TextField
          label={ip ? 'ОГРНИП' : 'ОГРН'}
          value={p.ogrn || ''}
          onChange={(e) => patch({ ogrn: e.target.value })}
        />
        {!ip && (
          <TextField label="КПП" value={p.kpp || ''} onChange={(e) => patch({ kpp: e.target.value })} />
        )}
        <TextField label="ОКВЭД" value={p.okved || ''} onChange={(e) => patch({ okved: e.target.value })} />
        <TextField label="ОКПО" value={p.okpo || ''} onChange={(e) => patch({ okpo: e.target.value })} />
        <TextField
          label="План перехода"
          select
          value={p.plan || ''}
          onChange={(e) => patch({ plan: e.target.value, plan_sent: false, plan_date: null })}
        >
          <MenuItem value="">Без смены режима</MenuItem>
          <MenuItem value="usn">УСН 6%</MenuItem>
          {p.entity === 'ooo' && <MenuItem value="ausn">АУСН 8%</MenuItem>}
        </TextField>
        {p.plan && (
          <TextField
            {...dateProps}
            label="Плановая дата"
            value={p.plan_date || ''}
            onChange={(e) => patch({ plan_date: e.target.value || null })}
          />
        )}
      </Box>
      {p.plan && (
        <FormControlLabel
          control={
            <Checkbox checked={!!p.plan_sent} onChange={(e) => patch({ plan_sent: e.target.checked })} />
          }
          label="Уведомление о переходе подано"
        />
      )}
      {ip && (
        <FormControlLabel
          control={
            <Checkbox
              checked={!!p.planned_patent}
              onChange={(e) => patch({ planned_patent: e.target.checked })}
            />
          }
          label="Планируется патент. Добавьте его ниже только после получения"
        />
      )}
      <TextField
        multiline
        label="Сведения и основания"
        value={p.notes || ''}
        onChange={(e) => patch({ notes: e.target.value })}
      />
      {ip && (
        <>
          {p.patents.map((pat, i) => {
            const change = (v: Partial<typeof pat>) =>
              patch({ patents: p.patents.map((x, j) => (i === j ? { ...x, ...v } : x)) });
            return (
              <Stack key={i} spacing={2}>
                <Divider>Патент {i + 1}</Divider>
                <Box sx={grid}>
                  <TextField
                    required
                    label="Номер патента"
                    value={pat.number}
                    onChange={(e) => change({ number: e.target.value })}
                  />
                  <TextField
                    type="number"
                    label="Стоимость, ₽"
                    value={pat.cost ?? ''}
                    inputProps={{ min: 1 }}
                    onChange={(e) => change({ cost: e.target.value ? +e.target.value : null })}
                  />
                  <TextField
                    required
                    {...dateProps}
                    label="Начало"
                    value={pat.start}
                    onChange={(e) => change({ start: e.target.value })}
                  />
                  <TextField
                    required
                    {...dateProps}
                    label="Окончание"
                    value={pat.end}
                    onChange={(e) => change({ end: e.target.value })}
                  />
                  <TextField
                    {...dateProps}
                    label="Первый срок по документу"
                    helperText="Если платёж разбит на части"
                    value={pat.first_due || ''}
                    onChange={(e) => change({ first_due: e.target.value || null })}
                  />
                  <Button onClick={() => patch({ patents: p.patents.filter((_, j) => i !== j) })}>
                    Убрать патент
                  </Button>
                </Box>
              </Stack>
            );
          })}
          <Button
            variant="outlined"
            onClick={() =>
              patch({
                patents: [
                  ...p.patents,
                  {
                    number: '',
                    start: p.year + '-01-01',
                    end: p.year + '-12-31',
                    cost: null,
                    first_due: null,
                  },
                ],
              })
            }
          >
            Добавить патент{p.regime !== 'psn' ? ' при совмещении' : ''}
          </Button>
        </>
      )}
      <Divider>Счета для сверки</Divider>
      {p.feed && (
        <Alert severity="info">
          Выписка Точки •{p.feed.mask} уже подключена по ИНН. Ниже доступны дополнительные счета.
        </Alert>
      )}
      <Typography variant="body2">
        Выберите только счета этого плательщика. Один счёт можно закрепить за одним ИНН в пределах года.
      </Typography>
      <Box>
        {accounts
          .filter((a) => !initial.feed || !a.name.toLowerCase().includes('точка'))
          .map((a) => (
            <FormControlLabel
              key={a.id}
              label={
                a.name +
                (a.owner_scope === 'personal' ? ' · личный' : a.owner_scope === 'mixed' ? ' · смешанный' : '')
              }
              control={
                <Checkbox
                  checked={p.accounts.includes(a.id)}
                  onChange={(e) =>
                    patch({
                      accounts: e.target.checked
                        ? [...p.accounts, a.id]
                        : p.accounts.filter((k) => k !== a.id),
                    })
                  }
                />
              }
            />
          ))}
        {!accounts.length && 'Нет доступных счетов'}
      </Box>
      {p.id && (
        <Alert severity="info">
          После изменения условий календарь обновится. Отмеченные и добавленные вручную задачи сохраняются.
          Проверьте их применимость.
        </Alert>
      )}
    </Form>
  );
}

export function TaskForm({ data, profileId, close, saved }: { data: Dashboard; profileId: number } & Common) {
  const [draft, set] = useState({
    profile_id: profileId || data.profiles[0].id!,
    title: '',
    kind: 'review',
    channel: 'internal',
    due: data.today,
    reason: '',
  });
  const field = (k: keyof typeof draft) => ({
    value: draft[k],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) =>
      set({ ...draft, [k]: k === 'profile_id' ? Number(e.target.value) : e.target.value }),
  });
  return (
    <Form
      title="Добавить обязательство"
      close={close}
      submit={async () => {
        await api.post('/accounting/tasks', draft);
        await saved(draft.profile_id);
      }}
    >
      <TextField select label="Плательщик и год" {...field('profile_id')}>
        {data.profiles.map((p) => (
          <MenuItem value={p.id} key={p.id}>
            {label(p)}
          </MenuItem>
        ))}
      </TextField>
      <TextField required label="Что сделать" inputProps={{ maxLength: 180 }} {...field('title')} />
      <Box sx={grid}>
        <TextField select label="Тип" {...field('kind')}>
          {options(kinds)}
        </TextField>
        <TextField
          required
          type="date"
          InputLabelProps={{ shrink: true }}
          label="Срок по документу"
          {...field('due')}
        />
      </Box>
      <TextField select label="Инструкция" {...field('channel')}>
        {options(Object.fromEntries(Object.entries(guides).map(([k, v]) => [k, v.title])))}
      </TextField>
      <TextField
        required
        multiline
        minRows={2}
        label="Основание и период"
        placeholder="Номер требования, событие или пункт договора"
        {...field('reason')}
      />
    </Form>
  );
}
export function TaskDetails({
  task: t,
  prepareXml,
  profile: p,
  close,
  saved,
  today,
}: { task: Task; profile: Profile; today: string; prepareXml: () => void } & Common) {
  const [state, setState] = useState(t.state);
  const [note, setNote] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [amount, setAmount] = useState(t.amount?.toString() || '');
  const [error, setError] = useState('');
  const g = guideFor(t, p);
  const expired = g.url === 'https://service.nalog.ru/nbo/' && today >= '2027-07-01';
  return (
    <Form
      title={t.title}
      close={close}
      button="Записать в LMS"
      submit={async () => {
        const body = new FormData();
        body.append('revision', String(t.revision));
        body.append('state', state);
        body.append('note', note);
        if (amount !== '') body.append('amount', amount);
        if (file) body.append('file', file);
        await api.post('/accounting/tasks/' + t.id + '/events', body, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        await saved();
      }}
    >
      <Typography fontWeight={650}>
        {label(p)} · ИНН {p.inn}
      </Typography>
      <Typography variant="body2">
        {t.kind === 'review' ? 'Внутренняя проверка' : 'Срок'} · {dateLabel(t.due)} ·{' '}
        {p.responsible || 'Владелец'}
      </Typography>
      <Box sx={{ bgcolor: 'action.hover', borderRadius: 2, p: 2 }}>
        <b>Почему у меня эта задача?</b>
        <Typography variant="body2" mt={0.5}>
          {t.reason}
        </Typography>
      </Box>
      {t.channel === 'patent' &&
        p.patents
          .filter((a) => t.title.endsWith('№ ' + a.number))
          .map((a) => (
            <Typography key={a.number}>
              Патент с {dateLabel(a.start)} по {dateLabel(a.end)}. Стоимость по профилю —{' '}
              {a.cost ? a.cost + ' ₽' : 'не указана'}. Проверьте остаток отдельно.
            </Typography>
          ))}
      {t.channel === 'vat' && (
        <Alert severity="warning">
          Бесплатная сдача НДС через НБО недоступна. Уточните законный канал в инспекции заранее.
        </Alert>
      )}
      {g.url === 'https://service.nalog.ru/nbo/' && (
        <Alert severity="info">
          {expired
            ? 'Уточните продление сервиса перед сдачей.'
            : 'Срок пилота бесплатной сдачи ФНС — до 1 июля 2027 года.'}
        </Alert>
      )}
      <Box>
        <Typography fontWeight={700}>{g.title} · порядок действий</Typography>
        <Box component="ol" sx={{ pl: 2.5, m: 0, '& li': { mt: 1 } }}>
          {g.steps.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </Box>
      </Box>
      <Stack direction="row" gap={1} flexWrap="wrap">
        {g.url && !expired && (
          <Button variant="outlined" component="a" href={g.url} target="_blank" rel="noopener noreferrer">
            {g.action} ↗
          </Button>
        )}
        {g.source && (
          <Button component="a" href={g.source} target="_blank" rel="noopener noreferrer">
            Основание ↗
          </Button>
        )}
      </Stack>
      <Typography variant="body2" color="text.secondary">
        {g.proof} LMS не отправляет документы. Проверьте доступность формы, полномочия и средства подписи без
        доплат.
      </Typography>
      {t.code === 'usn-report' && (
        <Button type="button" variant="outlined" onClick={prepareXml}>
          Подготовить декларацию УСН в XML
        </Button>
      )}
      {['report', 'request'].includes(t.kind) && <Packages task={t} />}
      <Divider>Результат</Divider>
      {t.kind === 'payment' && (
        <TextField
          type="number"
          label="Сумма по сверке, ₽"
          value={amount}
          inputProps={{ min: 0, step: '0.01' }}
          onChange={(e) => setAmount(e.target.value)}
          helperText="Если сумма неизвестна, оставьте поле пустым."
        />
      )}
      {t.kind === 'payment' &&
        p.feed &&
        !t.code?.startsWith('manual:') &&
        (['ens', 'patent'].includes(t.channel) || t.code?.startsWith('ausn-pay-')) && (
          <Enp key={t.id + ':' + amount} task={t} profile={p} amount={amount} saved={saved} />
        )}
      <TextField select label="Состояние" value={state} onChange={(e) => setState(e.target.value)}>
        {Object.entries(states)
          .filter(([v]) => t.kind !== 'review' || !['sent', 'rejected'].includes(v))
          .map(([v, n]) => (
            <MenuItem key={v} value={v}>
              {n}
            </MenuItem>
          ))}
      </TextField>
      {state === 'sent' && <Alert severity="info">Задача останется открытой до проверки ответа.</Alert>}
      <TextField
        required={['confirmed', 'excluded', 'rejected'].includes(state)}
        multiline
        minRows={2}
        label="Подтверждение или причина"
        inputProps={{ maxLength: 2000 }}
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder="Дата и номер квитанции, итог сверки или основание исключения"
      />
      <Button component="label" variant="outlined">
        {file ? file.name : 'Прикрепить PDF, PNG или JPEG до 5 МБ'}
        <input
          type="file"
          hidden
          accept=".pdf,.png,.jpeg,.jpg"
          onChange={(e) => setFile(e.target.files?.[0] || null)}
        />
      </Button>
      {file && <Button onClick={() => setFile(null)}>Убрать файл</Button>}
      <Typography variant="caption">Не прикрепляйте ключи подписи, коды доступа или пароли.</Typography>
      {!!t.events.length && <Divider>История</Divider>}
      {error && <Alert severity="error">{error}</Alert>}
      {t.events.map((e) => (
        <Box key={e.id} sx={{ overflowWrap: 'anywhere' }}>
          <Chip size="small" label={states[e.state]} />{' '}
          {new Date(e.created_at).toLocaleString('ru-RU', { timeZone: 'Asia/Irkutsk' })}
          <Typography>{e.note}</Typography>
          {e.file_type && (
            <Button onClick={() => fetchFile(e).catch((err) => setError(errorText(err)))}>
              Скачать {e.file_type.toUpperCase()}
            </Button>
          )}
        </Box>
      ))}
    </Form>
  );
}

export function nextProfile(p: Profile) {
  const start = p.year + 1 + '-01-01';
  return {
    ...emptyProfile(start),
    inn: p.inn,
    name: p.name,
    entity: p.entity,
    region: p.region,
    responsible: p.responsible,
    accounts: p.accounts,
    ogrn: p.ogrn,
    kpp: p.kpp,
    okpo: p.okpo,
    okved: p.okved,
    legal_name: p.legal_name,
    notes: p.notes,
    regime: p.regime,
    plan: p.plan,
    planned_patent: p.planned_patent,
    plan_date: p.plan_date,
    plan_sent: p.plan_sent,
  };
}
