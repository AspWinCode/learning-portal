export const INTERACTIVE_MARKER = '<!-- codelab-interactive:v1 -->';
export const isInteractiveLecture = (content?: string | null) => !!content?.startsWith(INTERACTIVE_MARKER);
export type Answer = number | string | (number | null)[] | null;
export type Question = { id: string; title: string; type: 'multi' | 'single' | 'digits' | 'match'; options?: string[]; prompts?: string[]; optionsByRow?: string[][]; answer: Answer; hints?: string[]; explain?: string; topic?: string };
export type Lesson = { title: string; theory: string; guided: string; projectIntro: string; practice: Question[]; project: Question[]; exams: Question[][]; rubric: string[]; simulation?: AudioStudioSimulation | FilesWorkshopSimulation };

export type FilesWorkshopSimulation = {kind:'files-workshop-v1'; title:string; goal:string; handsOn?:true};
export type AudioStudioSimulation = {
  kind: 'audio-studio-v1'; title: string; goal: string;
  devices: { id: string; label: string; description: string; required: boolean }[];
  blocks: { id: string; action: string; tool: string; result: string }[];
  duration: number; pauseStart: number; pauseEnd: number;
};
const simulationText = (v: unknown, max=400): v is string => typeof v==='string' && v.trim().length>0 && v.length<=max;
const validId = (v: unknown): v is string => typeof v==='string' && /^[a-zA-Z0-9_-]{1,50}$/.test(v);
const exactKeys = (value: unknown, keys: string[]) => !!value && typeof value==='object' && !Array.isArray(value) && Object.keys(value).length===keys.length && Object.keys(value).every(key=>keys.includes(key));
const uniqueIds = (values: { id: string }[]) => new Set(values.map(v=>v.id)).size===values.length;
export function simulationProblem(value: unknown): string {
  if(!value || typeof value!=='object' || Array.isArray(value))return 'Симулятор: выберите поддерживаемый шаблон.';
  if((value as FilesWorkshopSimulation).kind==='files-workshop-v1'){
    const s=value as FilesWorkshopSimulation;
    if(!(exactKeys(s,['kind','title','goal'])||exactKeys(s,['kind','title','goal','handsOn'])&&s.handsOn===true))return 'Симулятор: присутствуют неизвестные или отсутствующие поля.';
    if(!simulationText(s.title)||!simulationText(s.goal,1000))return 'Симулятор: заполните название (до 400 символов) и цель (до 1000).';
    return '';
  }
  const s=value as AudioStudioSimulation;
  if(!exactKeys(s,['kind','title','goal','devices','blocks','duration','pauseStart','pauseEnd']))return 'Симулятор: присутствуют неизвестные или отсутствующие поля.';
  if(s.kind!=='audio-studio-v1')return 'Симулятор: неизвестный тип шаблона.';
  if(!simulationText(s.title)||!simulationText(s.goal,1000))return 'Симулятор: заполните название (до 400 символов) и цель (до 1000).';
  if(!Array.isArray(s.devices)||s.devices.length<3||s.devices.length>8)return 'Симулятор: нужно от 3 до 8 устройств.';
  if(!s.devices.every(d=>exactKeys(d,['id','label','description','required'])&&validId(d.id)&&simulationText(d.label)&&simulationText(d.description)&&typeof d.required==='boolean'))return 'Симулятор: заполните названия и описания всех устройств; идентификаторы должны быть корректными.';
  if(!uniqueIds(s.devices))return 'Симулятор: идентификаторы устройств должны быть уникальными.';
  if(s.devices.filter(d=>d.required).length!==2)return 'Симулятор: отметьте ровно два нужных устройства.';
  if(!Array.isArray(s.blocks)||s.blocks.length!==4)return 'Симулятор: требуется ровно четыре шага.';
  if(!s.blocks.every(b=>exactKeys(b,['id','action','tool','result'])&&validId(b.id)&&simulationText(b.action)&&simulationText(b.tool)&&simulationText(b.result)))return 'Симулятор: заполните действие, инструмент и результат каждого из четырёх шагов.';
  if(!uniqueIds(s.blocks))return 'Симулятор: идентификаторы шагов должны быть уникальными.';
  if(!Number.isInteger(s.duration)||s.duration<20||s.duration>300)return 'Симулятор: длительность дорожки — целое число от 20 до 300 секунд.';
  if(!Number.isInteger(s.pauseStart)||!Number.isInteger(s.pauseEnd)||s.pauseStart<1||s.pauseEnd>=s.duration||s.pauseEnd<=s.pauseStart)return 'Симулятор: отметьте начало и конец паузы целыми секундами внутри дорожки (начало меньше конца).';
  return '';
}
const strings = (v: unknown, limit=30): v is string[] => Array.isArray(v) && v.length <= limit && v.every(x=>typeof x==='string' && x.length <= 4000);
const string = (v:unknown, limit=4000):v is string=>typeof v==='string' && v.length<=limit;
const index = (n: unknown, size:number): n is number=>Number.isInteger(n) && Number(n)>=0 && Number(n)<size;
function question(q: any): q is Question {
  if (!q || typeof q.id !== 'string' || !/^[a-zA-Z0-9_-]{1,50}$/.test(q.id) || !string(q.title) || (q.hints!==undefined && !strings(q.hints,5)) || (q.explain!==undefined && !string(q.explain)) || (q.topic!==undefined && !string(q.topic))) return false;
  if(q.type==='match') {
    if(!strings(q.prompts,20)||!q.prompts.length||!(q.optionsByRow===undefined?strings(q.options,20):(Array.isArray(q.optionsByRow)&&q.optionsByRow.length===q.prompts.length&&q.optionsByRow.every((a:unknown)=>strings(a,20)))))return false;
    return Array.isArray(q.answer)&&q.answer.length===q.prompts.length&&q.answer.every((n:unknown,i:number)=>index(n,(q.optionsByRow?.[i]||q.options).length));
  }
  if(!strings(q.options,20)||q.options.length<2)return false;
  if(q.type==='single')return index(q.answer,q.options.length);
  if(q.type==='multi')return Array.isArray(q.answer)&&q.answer.length>0&&new Set(q.answer).size===q.answer.length&&q.answer.every((n:unknown)=>index(n,q.options.length));
  return q.type==='digits'&&q.options.length<=9&&typeof q.answer==='string'&&/^[1-9]{1,9}$/.test(q.answer)&&[...q.answer].every(c=>Number(c)<=q.options.length)&&[...q.answer].join('')===[...new Set(q.answer)].sort().join('');
}
export function parseInteractiveLecture(content:string):Lesson {
  if(!isInteractiveLecture(content)||content.length>8_000_000)throw new Error('Неверный формат или файл больше допустимого размера (8 МБ).');
  let data:Lesson; try{data=JSON.parse(content.slice(INTERACTIVE_MARKER.length)) as Lesson;}catch{throw new Error('Неверный JSON. Проверьте исходник либо импортируйте корректный .clesson.');}
  if(!data||!string(data.title)||!string(data.theory,7_500_000)||!string(data.guided,100_000)||!string(data.projectIntro,10_000)||!strings(data.rubric,20)||!Array.isArray(data.practice)||data.practice.length>60||!Array.isArray(data.project)||data.project.length>30||!Array.isArray(data.exams)||data.exams.length>10||data.exams.some(e=>!Array.isArray(e)||!e.length||e.length>40)) throw new Error('Проверьте структуру интерактивного урока.');
  const all=[...data.practice,...data.project,...data.exams.flat()];
  const invalid=all.findIndex(q=>!question(q)); if(invalid>=0)throw new Error('Проверьте тип, варианты и правильный ответ: '+(all[invalid]?.title||all[invalid]?.id||'вопрос '+(invalid+1))); if(new Set(all.map(q=>q.id)).size!==all.length)throw new Error('Повторяющиеся идентификаторы вопросов.');
  if(data.simulation!==undefined){const problem=simulationProblem(data.simulation);if(problem)throw new Error(problem);}
  if(data.simulation===undefined&&(!data.practice.length||!data.exams.length))throw new Error('Без симулятора добавьте хотя бы одно задание практики и один вариант контрольной.');
  return data;
}

// Human-friendly validation of visible fields; the wire parser remains compatible.
export function validateLectureFields(data:Lesson){
  if(data.simulation===undefined&&(!data.practice.length||!data.exams.length))throw new Error('Без симулятора добавьте хотя бы одно задание практики и один вариант контрольной.');
  if(data.simulation!==undefined){const problem=simulationProblem(data.simulation);if(problem)throw new Error(problem);}
  if(!data.title.trim())throw new Error('Введите заголовок внутри лекции.');
  for(const [section,questions] of [['Практика',data.practice],['Проект',data.project],...data.exams.map((q,i)=>[`Контрольная ${i+1}`,q])] as [string,Question[]][]){
    questions.forEach((q,i)=>{
      const prefix=`${section}, задание ${i+1}: `;
      if(!q.title.trim())throw new Error(prefix+'введите формулировку.');
      const opts=q.type==='match'?(q.optionsByRow?.flat()||q.options||[]):q.options||[];
      if(!opts.length||opts.some(x=>!x.trim())||q.prompts?.some(x=>!x.trim()))throw new Error(prefix+'заполните варианты и строки ответа.');
      if(q.hints?.some(x=>!x.trim()))throw new Error(prefix+'заполните или удалите пустые подсказки.');
    });
  }
  if(data.rubric.some(x=>!x.trim()))throw new Error('Заполните или удалите пустые критерии проекта.');
}