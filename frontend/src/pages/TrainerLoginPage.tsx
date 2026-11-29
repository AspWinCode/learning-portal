import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert,
  Box,
  Button,
  InputAdornment,
  IconButton,
  TextField,
  Typography,
} from '@mui/material';
import { AutoStories, Visibility, VisibilityOff } from '@mui/icons-material';
import { alpha } from '@mui/material/styles';
import { useAuth } from '../contexts/AuthContext';

const TrainerLoginPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const { loginAsTrainer } = useAuth();

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError('');
    setLoading(true);
    try {
      await loginAsTrainer(email, password);
      navigate('/trainer-cockpit', { replace: true });
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : err.response?.status === 401
        ? 'Неверный email или пароль'
        : 'Не удалось войти. Проверьте данные и доступность сервера.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box sx={{ minHeight: '100vh', display: 'flex', bgcolor: '#F7F4EE' }}>
      <Box sx={{ display: { xs: 'none', md: 'flex' }, width: '46%', p: 7, flexDirection: 'column', justifyContent: 'space-between', color: '#FFF', background: 'linear-gradient(150deg, #173B3F 0%, #205C59 52%, #D97941 150%)', position: 'relative', overflow: 'hidden' }}>
        <Box sx={{ position: 'absolute', width: 460, height: 460, borderRadius: '50%', right: -180, top: -130, bgcolor: 'rgba(255,255,255,.08)' }} />
        <Box sx={{ position: 'relative', display: 'flex', alignItems: 'center', gap: 1.5 }}>
          <Box sx={{ width: 44, height: 44, borderRadius: 2.5, display: 'grid', placeItems: 'center', bgcolor: '#F4B183', color: '#173B3F' }}><AutoStories /></Box>
          <Typography sx={{ fontWeight: 800, letterSpacing: '-.02em' }}>Learning Portal</Typography>
        </Box>
        <Box sx={{ position: 'relative', maxWidth: 430 }}>
          <Typography sx={{ fontSize: '2.55rem', lineHeight: 1.08, fontWeight: 800, letterSpacing: '-.04em', mb: 2 }}>Ваш класс.<br />Ваши правила.</Typography>
          <Typography sx={{ color: alpha('#FFF', .76), lineHeight: 1.7 }}>Кабинет тренера для занятий, групп, обратной связи и развития учеников.</Typography>
          <Box sx={{ display: 'flex', gap: 1, mt: 4, flexWrap: 'wrap' }}>
            {['Группы', 'Расписание', 'Прогресс'].map((item) => <Box key={item} sx={{ px: 1.5, py: .75, borderRadius: 99, bgcolor: 'rgba(255,255,255,.12)', fontSize: '.8rem' }}>{item}</Box>)}
          </Box>
        </Box>
        <Typography sx={{ position: 'relative', color: alpha('#FFF', .5), fontSize: '.75rem' }}>Панель преподавателя • {new Date().getFullYear()}</Typography>
      </Box>

      <Box sx={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', p: { xs: 3, sm: 6 } }}>
        <Box sx={{ width: '100%', maxWidth: 410 }}>
          <Box sx={{ display: { xs: 'flex', md: 'none' }, alignItems: 'center', gap: 1.2, mb: 5 }}>
            <Box sx={{ width: 38, height: 38, borderRadius: 2, display: 'grid', placeItems: 'center', bgcolor: '#205C59', color: '#FFF' }}><AutoStories fontSize="small" /></Box>
            <Typography sx={{ fontWeight: 800, color: '#173B3F' }}>Learning Portal</Typography>
          </Box>
          <Typography sx={{ color: '#173B3F', fontWeight: 800, fontSize: '2rem', letterSpacing: '-.04em' }}>Вход тренера</Typography>
          <Typography sx={{ mt: 1, mb: 4, color: '#6D7775' }}>Войдите, чтобы открыть свой кабинет</Typography>
          {error && <Alert severity="error" sx={{ mb: 2.5 }}>{error}</Alert>}
          <Box component="form" onSubmit={handleSubmit} sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <TextField required fullWidth label="Рабочий email" type="email" autoComplete="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
            <TextField required fullWidth label="Пароль" type={showPassword ? 'text' : 'password'} autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} InputProps={{ endAdornment: <InputAdornment position="end"><IconButton onClick={() => setShowPassword((value) => !value)} edge="end">{showPassword ? <VisibilityOff /> : <Visibility />}</IconButton></InputAdornment> }} />
            <Button type="submit" fullWidth size="large" disabled={loading} sx={{ mt: 1, bgcolor: '#205C59', color: '#FFF', '&:hover': { bgcolor: '#173B3F' } }}>{loading ? 'Входим...' : 'Войти в кабинет'}</Button>
          </Box>
          <Button fullWidth variant="text" onClick={() => navigate('/login')} sx={{ mt: 2, color: '#6D7775' }}>Вернуться к общему входу</Button>
        </Box>
      </Box>
    </Box>
  );
};

export default TrainerLoginPage;
