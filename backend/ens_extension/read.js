// Isolated world. Inspect rendered text only. No requests, form fields or persistent storage.
(()=>{
const source=location.origin==='https://lkip2.nalog.ru'?'ip':'ul';
const clean=s=>s.replace(/[\s\u200b]+/g,' ').trim();
const key=s=>clean(s).toLowerCase().replace(/ё/g,'е').replace(/[, ]*(?:руб(?:лей)?\.?|₽)$/,'').trim();
function amount(s){
 const x=key(s).replace(/[−–]/g,'-');
 if(!/^[+-]?\s*(?:\d{1,12}|\d{1,3}(?: \d{3}){1,3})(?:[,.]\d{1,2})?$/.test(x))return null;
 const n=Number(x.replace(/ /g,'').replace(',','.'));
 return Math.round(n*100)
}
function read(){
 const text=document.body.innerText;
 if(!/единый налоговый сч[её]т|(?:^|[^а-яё])енс(?:$|[^а-яё])/iu.test(text))return {error:'Откройте раздел «Единый налоговый счёт».'};
 const inns=[...new Set(Array.from(text.matchAll(/ИНН(?:\s*\/\s*КПП)?\s*[:№]?\s*(\d{10,12})(?!\d)/giu),m=>m[1]).filter(x=>x.length===(source==='ip'?12:10)))];
 if(inns.length!==1)return {error:'Нужен единственный видимый ИНН владельца. Откройте реквизиты рядом с ЕНС.'};
 const balances=new Set(),rows=[];
 const dates=new Set();
 let skipped=0;
 const lines=text.split(/\n/).map(clean).filter(Boolean);
 for(const [i,line] of lines.entries()){
   const m=line.match(/^(?:текущее\s+)?сальдо (?:енс|единого налогового сч[её]та)(?:\s+на\s+\d\d\.\d\d\.\d{4})?\s*:?\s*(.*)$/i);
   if(m){const asof=line.match(/на\s+(\d\d\.\d\d\.\d{4})/i);if(asof)dates.add(asof[1]);const value=amount(m[1]||lines[i+1]||'');if(value!==null)balances.add(value);else skipped++}
 }
 if(balances.size>1||dates.size>1)return {error:'Видно несколько разных сальдо. Откройте текущую сводку ЕНС.'};
 for(const table of document.querySelectorAll('table,[role=grid],[role=table]')){
   if(!table.getClientRects().length)continue;
   const tr=[...table.querySelectorAll('tr,[role=row]')].filter(x=>x.getClientRects().length && x.closest('table,[role=grid],[role=table]')===table);
   const cells=r=>[...r.querySelectorAll('td,th,[role=cell],[role=gridcell],[role=columnheader]')].map(c=>clean(c.innerText));
   if(!tr.length)continue;
   const h=cells(tr[0]).map(key);
   const col=(...a)=>h.findIndex(x=>a.includes(x));
   const tax=col('налог','наименование налога','вид налога','наименование обязательства','налог (сбор, взнос)','вид обязательства','налог/сбор');
   const period=col('налоговый период','период','отчетный период');
   const day=col('дата операции','дата','дата списания','срок уплаты');
   const kind=col('операция','вид операции','тип операции','наименование операции');
   const sum=col('сумма','сумма операции','сумма платежа');
   const fields={charged:col('начислено','сумма начислений'),credited:col('зачтено','уплачено','распределено','исполнено'),remaining:col('осталось уплатить','осталось оплатить','не уплачено','к уплате','задолженность','остаток к уплате')};
   const summary=tax>=0&&Object.values(fields).some(x=>x>=0);
   if(!summary&&(kind<0||sum<0)){skipped+=Math.max(0,tr.length-1);continue}
   for(const r of tr.slice(1)){
     const c=cells(r),name=c[tax]||'';
     if(c.length!==h.length||/^итого|^всего/i.test(c[0])||name.length>180){skipped++;continue}
     const row={tax:name,period:c[period]||'',day:c[day]||''};
     if(row.period.length>60||row.day.length>30){skipped++;continue}
     if(summary&&name){
       for(const [k,j] of Object.entries(fields))if(j>=0)row[k]=amount(c[j]);
       if(!Object.keys(fields).some(k=>row[k]!=null)){skipped++;continue}
       row.kind='summary';
     }else{
       const op=key(c[kind]||'');
       const value=amount(c[sum]||'');
       if(value===null){skipped++;continue}
       if(/^(пополнение енс|поступление енп|поступление единого налогового платежа|зачисление енп)$/.test(op)&&value>0){row.kind='deposit';row.deposit=value}
       else if(name&&/^(зачет в счет уплаты налога|распределение енп|списание в счет уплаты налога|исполнение обязанности|уплата налога)$/.test(op)){row.kind='allocation';row.credited=Math.abs(value)}
       else {skipped++;continue}
     }
     rows.push(row);
     if(rows.length>500)return {error:'Уточните период в кабинете. За один раз можно сверить до 500 строк.'}
   }
 }
 if(!balances.size&&!rows.length)return {error:'Не распознано сальдо или таблица. Откройте видимую сводку ЕНС либо детализацию с заголовками.'};
 return {inn:inns[0],source,balance_date:[...dates][0]||null,balance:[...balances][0]??null,rows,skipped};
}
let current;
function scan(){try{current=read()}catch{current={error:'Не удалось разобрать страницу'}}}
let timer;
new MutationObserver(()=>{clearTimeout(timer);timer=setTimeout(scan,800)}).observe(document.body,{subtree:true,childList:true,characterData:true});
scan();
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
 if(sender.id===chrome.runtime.id&&msg.type==='scan'){scan();reply(current)}
});
})();
