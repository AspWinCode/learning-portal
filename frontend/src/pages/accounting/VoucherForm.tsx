import React, { useState } from 'react';
import {
  Alert,
  Autocomplete,
  Box,
  Button,
  Checkbox,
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
import { Profile, errorText, label, money } from './model';
import { Book, BookLine, Editor, presets } from './bookTypes';

type Draft = BookLine & { amount: string };
const grid = { display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 1.75 };
function empty(amount = ''): Draft {
  return { amount, debit: '', credit: '', analytic: '', tax: '', patent: '', quantity: null, unit: '' };
}
export function VoucherForm({
  profile: p,
  book,
  editor,
  today,
  finish,
  close,
}: {
  profile: Profile;
  book: Book;
  editor: Editor;
  today: string;
  finish: () => void;
  close: () => void;
}) {
  const { kind, source: s } = editor;
  const opening = kind === 'opening',
    exclude = kind === 'exclude';
  const [key] = useState(() => crypto.randomUUID());
  const [day, setDay] = useState(
    s?.day ||
      (opening ? p.year + '-01-01' : today.slice(0, 4) === String(p.year) ? today : p.year + '-12-31'),
  );
  const [number, setNumber] = useState(s ? (s.id < 0 ? 'Точка № ' + -s.id : 'Журнал № ' + s.id) : '');
  const [party, setParty] = useState(s?.party || '');
  const [memo, setMemo] = useState(exclude ? '' : s?.description || '');
  const [project, setProject] = useState('');
  const [reviewed, setReviewed] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [lines, setLines] = useState<Draft[]>(exclude ? [] : [empty(s ? (s.cents / 100).toFixed(2) : '')]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const total = lines.reduce((acc, l) => acc + Math.round(Number(l.amount) * 100), 0);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    const data = new FormData();
    data.append(
      'document',
      JSON.stringify({
        key,
        kind,
        day,
        number,
        party,
        memo,
        project,
        source_id: s?.id,
        reviewed_duplicate: reviewed,
        lines: lines.map((v) => ({ ...v, tax: opening ? 'none' : v.tax })),
      }),
    );
    if (file) data.append('file', file);
    try {
      await api.post('/accounting/profiles/' + p.id + '/book', data, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      finish();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open fullWidth maxWidth="md" onClose={() => !busy && close()}>
      <DialogTitle>
        {exclude ? 'Исключить из сверки' : opening ? 'Входящие остатки' : 'Первичный документ'} · {label(p)}
      </DialogTitle>
      <DialogContent dividers>
        <Stack component="form" id="book-form" spacing={2} sx={{ pt: 1 }} onSubmit={save}>
          {s && (
            <Alert severity="info">
              № {Math.abs(s.id)} · {s.day} · {money(s.cents / 100)} · {s.description}. Запись в финансовом
              журнале и зачисление ученику не изменятся.
            </Alert>
          )}
          {(s?.duplicate || s?.category === 'ambiguous') && (
            <Alert severity="warning">
              {s.duplicate
                ? 'Возможный дубль с операцией № ' + s.duplicate
                : 'Неоднозначная связь с зачислением. Сверьте идентификаторы операций.'}
              <br />
              <FormControlLabel
                control={<Checkbox checked={reviewed} onChange={(e) => setReviewed(e.target.checked)} />}
                label="Обе операции проверены"
              />
            </Alert>
          )}
          {opening && (
            <Alert severity="info">
              Введите начальные сальдо на 1 января в корреспонденции со счётом 00. После ввода дебет и кредит
              должны совпасть.
            </Alert>
          )}
          <Box sx={grid}>
            <TextField
              type="date"
              InputLabelProps={{ shrink: true }}
              disabled={!!s || opening}
              required
              value={day}
              label="Дата учёта"
              inputProps={{ min: p.year + '-01-01', max: p.year + '-12-31' }}
              onChange={(e) => setDay(e.target.value)}
            />
            <TextField
              required
              value={number}
              label="Вид и номер документа"
              inputProps={{ maxLength: 120 }}
              onChange={(e) => setNumber(e.target.value)}
            />
            <TextField
              value={party}
              label="Контрагент или сотрудник"
              inputProps={{ maxLength: 200 }}
              onChange={(e) => setParty(e.target.value)}
            />
            <TextField
              value={project}
              label="Программа / источник средств"
              helperText="Обязательно для счёта 86"
              onChange={(e) => setProject(e.target.value)}
            />
          </Box>
          <TextField
            required
            multiline
            minRows={2}
            value={memo}
            inputProps={{ maxLength: 1500 }}
            label={exclude ? 'Причина исключения' : 'Содержание / основание'}
            onChange={(e) => setMemo(e.target.value)}
          />
          {!exclude && (
            <Typography variant="body2" color="text.secondary">
              Шаблон подставляет счета для проверки. Укажите нужные субсчета через точку. Включайте доход или
              расход в налоговый регистр только на дату признания по вашему режиму.
            </Typography>
          )}
          {lines.map((l, i) => {
            const change = (v: Partial<Draft>) =>
              setLines((prev) => prev.map((x, j) => (j === i ? { ...x, ...v } : x)));
            return (
              <Stack key={i} spacing={2} sx={{ p: 2, bgcolor: 'action.hover', borderRadius: 2 }}>
                <Divider>Проводка {i + 1}</Divider>
                <TextField
                  select
                  label="Подставить счета"
                  value=""
                  SelectProps={{ displayEmpty: true }}
                  InputLabelProps={{ shrink: true }}
                  onChange={(e) => {
                    const [name, debit, credit] = presets[+e.target.value];
                    change({ debit, credit });
                    if (!memo) setMemo(name);
                  }}
                >
                  <MenuItem value="">Выберите шаблон или введите вручную</MenuItem>
                  {presets.map(([n, d, c], j) =>
                    j > 0 && opening === (d === '00' || c === '00') ? (
                      <MenuItem key={n} value={j}>
                        {n} · {d} / {c}
                      </MenuItem>
                    ) : null,
                  )}
                </TextField>
                <Box sx={grid}>
                  {(['debit', 'credit'] as const).map((col) => (
                    <Autocomplete
                      key={col}
                      freeSolo
                      value={l[col]}
                      inputValue={l[col]}
                      options={Object.keys(book.accounts)
                        .filter((a) => opening || a !== '00')
                        .sort()}
                      onInputChange={(_, v) => change({ [col]: v })}
                      filterOptions={(opts, state) =>
                        opts.filter((k) =>
                          (k + ' ' + book.accounts[k]).toLowerCase().includes(state.inputValue.toLowerCase()),
                        )
                      }
                      renderOption={(props, k) => (
                        <li {...props} key={k}>
                          {k} · {book.accounts[k]}
                        </li>
                      )}
                      renderInput={(params) => (
                        <TextField
                          {...params}
                          required
                          label={col === 'debit' ? 'Дебет' : 'Кредит'}
                          helperText={book.accounts[l[col].slice(0, 2)] || 'Код счёта'}
                        />
                      )}
                    />
                  ))}
                  <TextField
                    type="number"
                    label="Сумма, ₽"
                    value={l.amount}
                    onChange={(e) => change({ amount: e.target.value })}
                    required
                    inputProps={{ min: '0.01', step: '0.01' }}
                  />
                  {!opening && (
                    <TextField
                      select
                      required
                      label="Налоговый регистр"
                      value={l.tax}
                      onChange={(e) => change({ tax: e.target.value, patent: '' })}
                    >
                      {Object.entries(book.tax_codes)
                        .filter(
                          ([k]) =>
                            k === 'none' ||
                            (k.startsWith('patent')
                              ? p.patents.length > 0
                              : ['usn', 'net', 'osno', 'ausn'].includes(p.regime) &&
                                (!['expense', 'cost_refund'].includes(k) ||
                                  !['usn', 'ausn'].includes(p.regime))),
                        )
                        .map(([k, v]) => (
                          <MenuItem key={k} value={k}>
                            {v}
                          </MenuItem>
                        ))}
                    </TextField>
                  )}
                  {l.tax.startsWith('patent') && (
                    <TextField
                      select
                      required
                      label="Патент"
                      value={l.patent}
                      onChange={(e) => change({ patent: e.target.value })}
                    >
                      {p.patents.map((v) => (
                        <MenuItem key={v.number} value={v.number}>
                          {v.number}
                        </MenuItem>
                      ))}
                    </TextField>
                  )}
                  <TextField
                    label="Аналитика / инвентарный номер"
                    value={l.analytic}
                    onChange={(e) => change({ analytic: e.target.value })}
                  />
                  <Stack direction="row" spacing={1}>
                    <TextField
                      type="number"
                      label="Количество"
                      value={l.quantity ?? ''}
                      inputProps={{ min: '0.001', step: '0.001' }}
                      onChange={(e) => change({ quantity: e.target.value || null })}
                    />
                    <TextField
                      label="Ед. изм."
                      value={l.unit}
                      onChange={(e) => change({ unit: e.target.value })}
                    />
                  </Stack>
                </Box>
                {lines.length > 1 && (
                  <Button color="error" onClick={() => setLines(lines.filter((_, k) => k !== i))}>
                    Убрать строку
                  </Button>
                )}
              </Stack>
            );
          })}
          {!exclude && (
            <Button variant="outlined" onClick={() => setLines([...lines, empty()])}>
              Добавить проводку
            </Button>
          )}
          <Button component="label">
            {file?.name || 'Прикрепить документ · PDF, JPEG, PNG до 5 МБ'}
            <input
              hidden
              type="file"
              accept=".pdf,.jpg,.jpeg,.png"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </Button>
          {file && <Button onClick={() => setFile(null)}>Убрать файл</Button>}
          <Typography variant="caption">
            Проведённые записи исправляются через сторно. Подписанный оригинал храните отдельно.
          </Typography>
        </Stack>
      </DialogContent>
      {error && <Alert severity="error">{error}</Alert>}
      <DialogActions sx={{ flexWrap: 'wrap' }}>
        {!exclude && (
          <Typography mr="auto" ml={1}>
            Итого {money(total / 100)}
          </Typography>
        )}
        <Button onClick={close} disabled={busy}>
          Отмена
        </Button>
        <Button
          form="book-form"
          type="submit"
          variant="contained"
          disabled={busy || ((!!s?.duplicate || s?.category === 'ambiguous') && !reviewed)}
        >
          {exclude ? 'Исключить' : 'Провести'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
