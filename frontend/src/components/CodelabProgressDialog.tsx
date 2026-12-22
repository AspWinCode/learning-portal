import { useEffect, useState } from 'react';
import { Alert, Button, CircularProgress, Dialog, DialogActions, DialogContent, DialogTitle, Stack, useMediaQuery } from '@mui/material';
import { getStudentCodelabProgress, type CodelabStudentProgress } from '../services/codelabApi';
import CodelabProgressPanel from './CodelabProgressPanel';
import { extractApiError } from '../utils/extractApiError';
import { useAuth } from '../contexts/AuthContext';
export type ProgressStudent = {id:number; full_name:string};
export default function CodelabProgressDialog({student,onClose}:{student:ProgressStudent|null;onClose:()=>void}){
 const {user}=useAuth();const mobile=useMediaQuery('(max-width:599px)');const [progress,setProgress]=useState<CodelabStudentProgress|null>(null);const [error,setError]=useState('');const [loading,setLoading]=useState(false);
 useEffect(()=>{let active=true;setProgress(null);setError('');if(!student){setLoading(false);return;}setLoading(true);getStudentCodelabProgress(student.id).then(value=>{if(active)setProgress(value);}).catch(e=>{if(active)setError(extractApiError(e,'Не удалось загрузить прогресс Codelab'));}).finally(()=>{if(active)setLoading(false);});return()=>{active=false;};},[student?.id,user?.id]);
 return <Dialog open={!!student} onClose={onClose} fullWidth maxWidth="lg" fullScreen={mobile}><DialogTitle>Прогресс Codelab — {student?.full_name}</DialogTitle><DialogContent dividers>{loading?<Stack alignItems="center" sx={{py:3}}><CircularProgress/></Stack>:error?<Alert severity="error">{error}</Alert>:progress?<CodelabProgressPanel progress={progress}/>:null}</DialogContent><DialogActions><Button onClick={onClose}>Закрыть</Button></DialogActions></Dialog>;
}
