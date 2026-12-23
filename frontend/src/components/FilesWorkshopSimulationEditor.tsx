import { Alert, Button, Paper, Stack, TextField, Typography } from '@mui/material';
import { type FilesWorkshopSimulation, simulationProblem } from '../utils/interactiveLectureFormat';
export default function FilesWorkshopSimulationEditor({value,onChange}:{value:FilesWorkshopSimulation;onChange:(v:FilesWorkshopSimulation|undefined)=>void}){
 const problem=simulationProblem(value);
 return <Paper variant="outlined" sx={{p:{xs:1.5,md:2},minWidth:0,borderColor:'primary.light'}}><Stack spacing={2}><Typography variant="subtitle1" fontWeight={700}>Интерактивный симулятор работы с файлами</Typography>
 <Alert severity="info">Фиксированный учебный шаблон v1: выбор программ, сортировка файлов, эксперимент переименование/экспорт, сборка пакета. Названия и цель редактируются; правила и виртуальные данные заданы проверенным сценарием.</Alert>
 {problem&&<Alert severity="warning" role="status">{problem}</Alert>}
 <TextField fullWidth label="Название симулятора" value={value.title} inputProps={{maxLength:400}} onChange={e=>onChange({...value,title:e.target.value})}/>
 <TextField fullWidth multiline label="Цель симулятора" value={value.goal} inputProps={{maxLength:1000}} onChange={e=>onChange({...value,goal:e.target.value})}/>
 <Button size="small" color="error" onClick={()=>{if(window.confirm('Удалить симулятор из этого проекта? Обычные задания и чек-лист останутся.'))onChange(undefined);}}>Удалить симулятор</Button>
 </Stack></Paper>;
}
