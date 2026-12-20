const el=id=>document.getElementById(id);
const money=n=>(n/100).toLocaleString('ru-RU',{style:'currency',currency:'RUB'});
async function run(){
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
 const scan=()=>chrome.tabs.sendMessage(tab.id,{type:'scan'});
 const data=await scan();
 if(data.error){el('info').textContent=data.error;return}
 el('info').textContent='ИНН '+data.inn+' · '+(data.balance==null?'сальдо не найдено':'сальдо '+money(data.balance));
 const labels={charged:'начислено',credited:'зачтено',remaining:'к уплате',deposit:'пополнение'};
 el('list').hidden=!data.rows.length;
 el('list').textContent=data.rows.map(r=>[r.tax,r.period,r.day,...Object.keys(labels).filter(k=>r[k]!=null).map(k=>labels[k]+' '+money(r[k]))].filter(Boolean).join(' · ')).join('\n');
 el('notice').textContent='Видимые строки · '+data.rows.length+'. Пропущено · '+data.skipped+'. Проверьте ИНН и суммы. Передача только в открытую вкладку tirskix.space, сохранение после отдельного подтверждения.';
 const btn=el('send');btn.hidden=false;
 btn.onclick=async()=>{
   btn.disabled=true;
   try{
    if(JSON.stringify(data)!==JSON.stringify(await scan()))throw Error('Данные изменились. Откройте расширение заново.');
    const tabs=await chrome.tabs.query({currentWindow:true});
    const targets=(await Promise.all(tabs.map(async t=>{
      try{if(await chrome.tabs.sendMessage(t.id,{type:'ready'}))return t.id}catch{}
    }))).filter(Boolean);
    if(targets.length!==1)throw Error('Откройте одну вкладку «Бухгалтерия» в этом окне и обновите её.');
    const ack=await chrome.tabs.sendMessage(targets[0],{type:'preview',data:{...data,observed:Date.now()}});
    if(!ack)throw Error('Откройте «Бухгалтерию» в LMS.');
    el('notice').textContent='Проверьте данные и подтвердите сохранение в LMS.';
    await chrome.tabs.update(targets[0],{active:true});
   }catch(e){el('notice').textContent=e.message;btn.disabled=false}
 };
}
run().catch(()=>{el('info').textContent='Откройте ЕНС в кабинете ИП или ЮЛ. После установки обновите вкладки ФНС и LMS.'});
