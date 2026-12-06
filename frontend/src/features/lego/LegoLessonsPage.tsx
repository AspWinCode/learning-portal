import React, { useEffect, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Alert, Button, Checkbox, Chip, FormControlLabel, Paper, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography } from '@mui/material';
import { LegoShell } from './LegoShell';
import { createLesson, formatDate, getGroup, listGroups, listLessons, LegoGroup, LegoLesson } from './legoApi';

const todayIso = () => new Date().toISOString().slice(0, 10);
const plusDays = (days: number) => {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
};

const STATUS_LABEL: Record<LegoLesson['status'], string> = {
  planned: 'Запланировано',
  completed: 'Отмечено',
  cancelled: 'Отменено',
};

const LegoLessonsPage: React.FC = () => {
  const [from, setFrom] = useState(todayIso());
  const [to, setTo] = useState(plusDays(14));
  const [lessons, setLessons] = useState<LegoLesson[]>([]);
  const [groups, setGroups] = useState<LegoGroup[]>([]);
  const [groupId, setGroupId] = useState('');
  const [lessonDate, setLessonDate] = useState(todayIso());
  const [error, setError] = useState<string | null>(null);
  const [lessonType, setLessonType] = useState<'regular' | 'makeup'>('regular');
  const [groupMembers, setGroupMembers] = useState<{ student_id: number; full_name: string }[]>([]);
  const [selectedStudentIds, setSelectedStudentIds] = useState<number[]>([]);

  const load = () =>
    listLessons({ date_from: from, date_to: to }).then(setLessons).catch(() => setError('Не удалось загрузить занятия'));

  useEffect(() => {
    load();
    listGroups().then(setGroups).catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [from, to]);

  const onCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!groupId) return;
    try {
      await createLesson({ group_id: Number(groupId), lesson_date: lessonDate, lesson_type: lessonType, student_ids: lessonType === 'makeup' ? selectedStudentIds : [] });
      load();
      setSelectedStudentIds([]);
    } catch {
      setError('Не удалось создать занятие');
    }
  };

  const onGroupChange = (value: string) => {
    setGroupId(value);
    setSelectedStudentIds([]);
    if (value) getGroup(Number(value)).then((g) => setGroupMembers(g.members)).catch(() => setGroupMembers([]));
    else setGroupMembers([]);
  };

  return (
    <LegoShell title="Занятия">
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      <Paper variant="outlined" sx={{ p: 2, mb: 3 }} component="form" onSubmit={onCreate}>
        <Typography variant="subtitle1" fontWeight={600} gutterBottom>Новое занятие</Typography>
        <Stack direction={{ xs: 'column', md: 'row' }} spacing={1.5} alignItems={{ md: 'center' }}>
          <TextField size="small" select SelectProps={{ native: true }} label="Группа" value={groupId} onChange={(e) => onGroupChange(e.target.value)} required>
            <option value="">Выберите группу</option>
            {groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
          </TextField>
          <TextField size="small" select SelectProps={{ native: true }} label="Тип" value={lessonType} onChange={(e) => { setLessonType(e.target.value as 'regular' | 'makeup'); setSelectedStudentIds([]); }}>
            <option value="regular">Обычное занятие</option>
            <option value="makeup">Отработка</option>
          </TextField>
          <TextField size="small" type="date" label="Дата" InputLabelProps={{ shrink: true }} value={lessonDate} onChange={(e) => setLessonDate(e.target.value)} />
          <Button type="submit" variant="contained">Создать {lessonType === 'makeup' ? 'отработку' : 'занятие'}</Button>
        </Stack>
        {lessonType === 'makeup' && (
          <Stack direction="row" spacing={1} flexWrap="wrap" sx={{ mt: 1 }}>
            {groupMembers.length ? groupMembers.map((member) => (
              <FormControlLabel key={member.student_id} control={<Checkbox checked={selectedStudentIds.includes(member.student_id)} onChange={(e) => setSelectedStudentIds((prev) => e.target.checked ? [...prev, member.student_id] : prev.filter((id) => id !== member.student_id))} />} label={member.full_name} />
            )) : <Typography variant="body2" color="text.secondary">Выберите группу, чтобы выбрать детей.</Typography>}
          </Stack>
        )}
      </Paper>

      <Stack direction="row" spacing={1.5} sx={{ mb: 2 }}>
        <TextField size="small" type="date" label="С" InputLabelProps={{ shrink: true }} value={from} onChange={(e) => setFrom(e.target.value)} />
        <TextField size="small" type="date" label="По" InputLabelProps={{ shrink: true }} value={to} onChange={(e) => setTo(e.target.value)} />
      </Stack>

      <Paper variant="outlined">
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Дата</TableCell>
              <TableCell>Время</TableCell>
              <TableCell>Группа</TableCell>
              <TableCell>Тип</TableCell>
              <TableCell align="right">Детей</TableCell>
              <TableCell>Статус</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {lessons.map((l) => (
              <TableRow key={l.id} hover component={RouterLink} to={`/lego/lessons/${l.id}`} sx={{ cursor: 'pointer', textDecoration: 'none', color: 'inherit' }}>
                <TableCell>{formatDate(l.lesson_date)}</TableCell>
                <TableCell>{l.start_time ? l.start_time.slice(0, 5) : '—'}</TableCell>
                <TableCell>{l.group_name}</TableCell>
                <TableCell>{l.lesson_type === 'makeup' ? 'Отработка' : 'Занятие'}</TableCell>
                <TableCell align="right">{l.students_count}</TableCell>
                <TableCell><Chip size="small" label={STATUS_LABEL[l.status]} color={l.status === 'completed' ? 'success' : l.status === 'cancelled' ? 'default' : 'primary'} /></TableCell>
              </TableRow>
            ))}
            {lessons.length === 0 && (
              <TableRow><TableCell colSpan={6}><Typography color="text.secondary">Занятий в периоде нет</Typography></TableCell></TableRow>
            )}
          </TableBody>
        </Table>
      </Paper>
    </LegoShell>
  );
};

export default LegoLessonsPage;
