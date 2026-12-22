import { Alert, Box, Button, Checkbox, Chip, FormControlLabel, IconButton, Paper, Stack, TextField, Typography } from '@mui/material';
import ArrowUpwardIcon from '@mui/icons-material/ArrowUpward';
import ArrowDownwardIcon from '@mui/icons-material/ArrowDownward';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import { type AudioStudioSimulation, simulationProblem } from '../utils/interactiveLectureFormat';

const move = <T,>(a:T[],i:number,j:number):T[] => { const copy=[...a]; [copy[i],copy[j]]=[copy[j],copy[i]]; return copy; };
const replace = <T,>(a:T[],i:number,value:T):T[] => a.map((v,j)=>j===i?value:v);
export function newAudioStudioSimulation(): AudioStudioSimulation {
  return {
    kind:'audio-studio-v1', title:'Школьная радиостудия',
    goal:'Записать объявление, вырезать паузу, сохранить до пятницы и воспроизвести его для школы.',
    devices:[
      {id:'camera',label:'Камера без микрофона',description:'Снимает изображение, но не записывает звук.',required:false},
      {id:'microphone',label:'Микрофон',description:'Принимает звук и передаёт его компьютеру.',required:true},
      {id:'printer',label:'Принтер',description:'Печатает информацию на бумаге.',required:false},
      {id:'speakers',label:'Колонки',description:'Преобразуют полученный сигнал в звук.',required:true},
      {id:'scanner',label:'Сканер',description:'Переводит изображения и документы в цифровую форму.',required:false},
    ],
    blocks:[
      {id:'record',action:'Записать объявление',tool:'Микрофон',result:'Аудиозапись в компьютере'},
      {id:'edit',action:'Удалить паузу',tool:'Программа монтажа',result:'Обработанная аудиозапись'},
      {id:'save',action:'Сохранить до пятницы',tool:'Накопитель',result:'Звуковой файл'},
      {id:'play',action:'Воспроизвести объявление',tool:'Колонки',result:'Слушатели услышали объявление'},
    ],
    duration:78, pauseStart:30, pauseEnd:39,
  };
}
function Moves({label,index,length,onMove,onRemove,removeDisabled}: {label:string;index:number;length:number;onMove:(newIndex:number)=>void;onRemove?:()=>void;removeDisabled?:boolean}){
  return <Stack direction="row" spacing={0.25}>
    <IconButton size="small" aria-label={`${label}: выше`} disabled={index===0} onClick={()=>onMove(index-1)}><ArrowUpwardIcon fontSize="small"/></IconButton>
    <IconButton size="small" aria-label={`${label}: ниже`} disabled={index===length-1} onClick={()=>onMove(index+1)}><ArrowDownwardIcon fontSize="small"/></IconButton>
    {onRemove&&<IconButton size="small" color="error" aria-label={`${label}: удалить`} disabled={removeDisabled} onClick={onRemove}><DeleteOutlineIcon fontSize="small"/></IconButton>}
  </Stack>;
}
export default function AudioStudioSimulationEditor({value,onChange}:{value?:AudioStudioSimulation;onChange:(value:AudioStudioSimulation|undefined)=>void}){
  if(!value)return <Paper variant="outlined" sx={{p:2}}><Stack spacing={1} alignItems="flex-start">
    <Typography variant="subtitle1" fontWeight={700}>Интерактивный симулятор проекта</Typography>
    <Typography variant="body2" color="text.secondary">Добавьте готовый шаблон радиостудии: виртуальные устройства, схема, монтаж дорожки и диагностика. Обычные вопросы и чек-лист остаются.</Typography>
    <Button variant="outlined" onClick={()=>onChange(newAudioStudioSimulation())}>Добавить симулятор радиостудии</Button>
  </Stack></Paper>;
  const patch=(fields:Partial<AudioStudioSimulation>)=>onChange({...value,...fields});
  const problem=simulationProblem(value);
  const numberField=(field:'duration'|'pauseStart'|'pauseEnd',label:string,min:number,max:number)=><TextField fullWidth type="number" label={label} value={Number.isFinite(value[field])?value[field]:''} inputProps={{min,max,step:1}} onChange={e=>patch({[field]:e.target.value===''?NaN:Number(e.target.value)})}/>;
  const required=value.devices.filter(d=>d.required).length;
  return <Paper variant="outlined" sx={{p:{xs:1.5,md:2},minWidth:0,borderColor:'primary.light'}}><Stack spacing={2}>
    <Stack direction="row" alignItems="center" flexWrap="wrap" gap={1}>
      <Typography variant="subtitle1" fontWeight={700}>Интерактивный симулятор проекта</Typography><Box flex={1}/>
      <Chip size="small" color="primary" label="Радиостудия"/>
      <Button size="small" color="error" onClick={()=>{if(window.confirm('Удалить симулятор из этого проекта? Обычные задания и чек-лист останутся.'))onChange(undefined);}}>Удалить симулятор</Button>
    </Stack>
    <Typography variant="caption" color="text.secondary">Всё выполняется виртуально. Не требуется доступ к реальному микрофону или записи звука. Изменения — только черновик.</Typography>
    {problem&&<Alert severity="warning" role="status">{problem}</Alert>}
    <TextField fullWidth label="Название симулятора" value={value.title} inputProps={{maxLength:400}} onChange={e=>patch({title:e.target.value})}/>
    <TextField fullWidth multiline label="Цель симулятора" value={value.goal} inputProps={{maxLength:1000}} onChange={e=>patch({goal:e.target.value})}/>
    <Typography variant="subtitle2" fontWeight={700}>1. Подключение устройств</Typography>
    <Typography variant="body2" color="text.secondary">Добавьте от 3 до 8 вариантов и отметьте ровно два нужных устройства. Отмечено: {required} из 2.</Typography>
    {value.devices.map((d,i)=><Paper key={d.id} variant="outlined" sx={{p:1.5}}><Stack spacing={1}>
      <Stack direction="row" alignItems="center" justifyContent="space-between" flexWrap="wrap"><Typography fontWeight={600}>Устройство {i+1}</Typography><Moves label={`Устройство ${i+1}`} index={i} length={value.devices.length} removeDisabled={value.devices.length<=3} onMove={j=>patch({devices:move(value.devices,i,j)})} onRemove={()=>{if(window.confirm('Удалить это устройство?'))patch({devices:value.devices.filter((_,k)=>k!==i)});}}/></Stack>
      <TextField fullWidth label={`Название устройства ${i+1}`} value={d.label} inputProps={{maxLength:400}} onChange={e=>patch({devices:replace(value.devices,i,{...d,label:e.target.value})})}/>
      <TextField fullWidth multiline label={`Описание устройства ${i+1}`} value={d.description} inputProps={{maxLength:400}} onChange={e=>patch({devices:replace(value.devices,i,{...d,description:e.target.value})})}/>
      <FormControlLabel control={<Checkbox checked={d.required} onChange={(_,checked)=>patch({devices:replace(value.devices,i,{...d,required:checked})})}/>} label={`Устройство ${i+1} необходимо`}/>
    </Stack></Paper>)}
    <Button variant="outlined" disabled={value.devices.length>=8} onClick={()=>patch({devices:[...value.devices,{id:'d-'+crypto.randomUUID(),label:'',description:'',required:false}]})}>Добавить устройство</Button>
    <Typography variant="subtitle2" fontWeight={700}>2. Схема движения звука</Typography>
    <Typography variant="body2" color="text.secondary">Введите четыре блока в правильном порядке. В ученической версии блоки будут перемешаны. Название программы монтажа укажите в поле «Инструмент» соответствующего блока.</Typography>
    {value.blocks.map((b,i)=><Paper key={b.id} variant="outlined" sx={{p:1.5}}><Stack spacing={1}>
      <Stack direction="row" alignItems="center" justifyContent="space-between" flexWrap="wrap"><Typography fontWeight={600}>Блок {i+1}</Typography><Moves label={`Блок ${i+1}`} index={i} length={value.blocks.length} onMove={j=>patch({blocks:move(value.blocks,i,j)})}/></Stack>
      <TextField fullWidth label={`Действие ${i+1}`} value={b.action} inputProps={{maxLength:400}} onChange={e=>patch({blocks:replace(value.blocks,i,{...b,action:e.target.value})})}/>
      <TextField fullWidth label={`Инструмент ${i+1}`} value={b.tool} inputProps={{maxLength:400}} onChange={e=>patch({blocks:replace(value.blocks,i,{...b,tool:e.target.value})})}/>
      <TextField fullWidth label={`Результат ${i+1}`} value={b.result} inputProps={{maxLength:400}} onChange={e=>patch({blocks:replace(value.blocks,i,{...b,result:e.target.value})})}/>
    </Stack></Paper>)}
    <Typography variant="subtitle2" fontWeight={700}>3. Монтаж дорожки</Typography>
    <Typography variant="body2" color="text.secondary">Укажите длительность и границы единственной паузы. Ученик выбирает и вырезает паузу, затем вычисляет новую длительность и проверяет её сложением.</Typography>
    <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
      {numberField('duration','Длительность, с',20,300)}
      {numberField('pauseStart','Начало паузы, с',1,299)}
      {numberField('pauseEnd','Конец паузы, с',2,299)}
    </Stack>
    <Typography variant="subtitle2" fontWeight={700}>4. Диагностика отсутствия звука</Typography>
    <Alert severity="info">Готовая безопасная симуляция: ученик проверяет громкость и устройство вывода, наблюдает результат и объясняет причину. Этот этап не требует дополнительной настройки.</Alert>
  </Stack></Paper>;
}
