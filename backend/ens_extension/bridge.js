chrome.runtime.onMessage.addListener((message,sender,reply)=>{
 if(sender.id!==chrome.runtime.id||location.origin!=='https://tirskix.space'||location.pathname!=='/owner/tax-calendar'||!document.querySelector('[data-ens-ready]'))return;
 if(message.type==='ready')reply(true);
 if(message.type==='preview'){
   window.postMessage({type:'lms-ens-preview',data:message.data},location.origin);
   reply(true);
 }
});
