import React, { useEffect, useState } from 'react';
import { Alert, Box, Stack, Button, Typography } from '@mui/material';
import { api } from '../../services/api/client';
import { Task, download, errorText } from './model';

type Pack = { id: number; created_at: string };
export function Packages({ task }: { task: Task }) {
  const url = '/accounting/tasks/' + task.id + '/packages';
  const [all, setAll] = useState<Pack[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  useEffect(() => {
    let active = true;
    api
      .get(url)
      .then((r) => {
        if (active) setAll(Array.isArray(r.data) ? r.data : []);
      })
      .catch((e) => {
        if (active) setErr(errorText(e));
      });
    return () => {
      active = false;
    };
  }, [url]);
  async function get(id?: number) {
    setBusy(true);
    setErr('');
    try {
      if (!id) {
        const result: Pack = (await api.post(url)).data;
        setAll((prev) => [result, ...prev.filter((p) => p.id !== result.id)]);
        id = result.id;
      }
      const r = await api.get('/accounting/packages/' + id, { responseType: 'blob' });
      download(r.data, 'task-' + task.id + '-v' + id + '.xlsx');
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Stack spacing={1} sx={{ p: 2, bgcolor: 'action.hover', borderRadius: 2 }}>
      <Typography fontWeight={700}>Пакет для сверки</Typography>
      <Typography variant="body2">
        За 14 дней до срока LMS начинает собирать регистры из проводок. После изменений обновите пакет. Excel
        предназначен для переноса показателей в официальную форму. Его нельзя отправить как декларацию.
      </Typography>
      <Button variant="outlined" disabled={busy} onClick={() => get()}>
        Подготовить и скачать Excel
      </Button>
      {err && <Alert severity="error">{err}</Alert>}
      {all.length > 0 && (
        <Box component="details">
          <summary>Версии · {all.length}</summary>
          {all.map((p) => (
            <Button key={p.id} disabled={busy} onClick={() => get(p.id)}>
              № {p.id} · {new Date(p.created_at).toLocaleString('ru-RU', { timeZone: 'Asia/Irkutsk' })}
            </Button>
          ))}
        </Box>
      )}
      <Typography variant="caption">
        Подпишите в кабинете. Ниже зафиксируйте отправку, а после проверки загрузите квитанцию или отказ.
        Скачивание пакета не изменяет статус.
      </Typography>
    </Stack>
  );
}
